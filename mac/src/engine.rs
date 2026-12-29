//! Installs what the server needs, starts it, watches it, and stops it only after the arm is down.
use crate::{page::Page, tr, update};
use anyhow::{Context, Result, bail};
use std::{
    env, fs,
    io::{BufRead, BufReader, Read, Write},
    net::{SocketAddr, TcpStream},
    os::unix::{fs::{OpenOptionsExt, PermissionsExt}, process::CommandExt},
    path::{Path, PathBuf},
    process::{Child, Command, Stdio},
    sync::{
        Arc, Mutex,
        mpsc::{Receiver, RecvTimeoutError, Sender},
    },
    time::{Duration, Instant},
};

const ADB_URL: &str =
    "https://dl.google.com/android/repository/platform-tools-latest-darwin.zip";
const VERSION: &str = env!("CARGO_PKG_VERSION");

#[derive(Clone, Debug, PartialEq)]
pub enum State {
    /// Nothing is installed yet. Waits for the person to press the button.
    NeedsSetup,
    Installing {
        step: usize,
        text: String,
    },
    Starting,
    Running {
        phone: bool,
        arm: String,
    },
    Updating(String),
    Stopping,
    Stopped,
    /// The server was turned off from outside. The app stays.
    Off,
    Failed(String),
}

#[derive(Clone, Debug, PartialEq)]
pub enum Order {
    /// Swap in this version, then open the app again.
    Update(String),
    Start,
    Restart,
    Stop,
}

pub struct Places {
    pub home: PathBuf,
    pub bundle: PathBuf,
    pub port: u16,
}

impl Places {
    pub fn find() -> Result<Self> {
        let home = match env::var_os("MAJU_HOME") {
            Some(p) => PathBuf::from(p),
            None => {
                let support = PathBuf::from(env::var_os("HOME").context("HOME")?).join("Library/Application Support");
                let home = support.join("Maju");
                let previous = support.join("DumDum");
                if !home.join("data").exists() && previous.join("data").is_dir() { previous } else { home }
            }
        };
        let bundle = match env::var_os("MAJU_BUNDLE") {
            Some(p) => PathBuf::from(p),
            None => env::current_exe()?
                .parent()
                .and_then(Path::parent)
                .context("bundle")?
                .join("Resources"),
        };
        let port = env::var("MAJU_PORT").ok().and_then(|p| p.parse().ok()).unwrap_or(8420);
        Ok(Self { home, bundle, port })
    }
    fn code(&self) -> PathBuf {
        self.home.join("app")
    }
    fn python(&self) -> PathBuf {
        self.home.join("venv/bin/python")
    }
    fn log(&self) -> PathBuf {
        self.home.join("server.log")
    }
    pub fn url(&self) -> String {
        format!("http://127.0.0.1:{}", self.port)
    }
    fn same(a: &Path, b: &Path) -> bool {
        matches!((fs::read(a), fs::read(b)), (Ok(a), Ok(b)) if a == b)
    }
    fn packages_ready(&self) -> bool {
        self.python().exists()
            && Self::same(&self.home.join("venv/installed.lock"), &self.bundle.join("brain/uv.lock"))
    }
    /// The first run asks before downloading. Later updates just run.
    pub fn installed(&self) -> bool {
        self.home.join("venv/installed.lock").exists()
    }
}

/// What the server says about itself. None when it isn't ours or isn't up.
pub fn health(port: u16) -> Option<(bool, String)> {
    let mut s =
        TcpStream::connect_timeout(&SocketAddr::from(([127, 0, 0, 1], port)), Duration::from_millis(500)).ok()?;
    s.set_read_timeout(Some(Duration::from_secs(2))).ok()?;
    write!(s, "GET /api/health HTTP/1.0\r\nHost: 127.0.0.1:{port}\r\n\r\n").ok()?;
    let mut text = String::new();
    s.read_to_string(&mut text).ok()?;
    let body: serde_json::Value = serde_json::from_str(text.split_once("\r\n\r\n")?.1).ok()?;
    (body["app"] == "maju")
        .then(|| (body["phone"] == true, body["arm"].as_str().unwrap_or("").to_string()))
}

fn run(command: &mut Command, mut line: impl FnMut(&str)) -> Result<()> {
    let name = command.get_program().to_string_lossy().into_owned();
    let mut child = command
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::piped())
        .spawn()
        .with_context(|| name.clone())?;
    let mut last = String::new();
    for text in BufReader::new(child.stderr.take().unwrap()).lines().map_while(Result::ok) {
        let text = text.trim().to_string();
        if !text.is_empty() {
            line(&text);
            last = text;
        }
    }
    if !child.wait()?.success() {
        bail!("{}", if last.is_empty() { name } else { last });
    }
    Ok(())
}

/// Claude Code, Codex and adb usually live in places only the login shell knows.
fn shell_path() -> String {
    let shell = env::var("SHELL").unwrap_or_else(|_| "/bin/zsh".into());
    let found = Command::new(shell)
        .args(["-lic", "printf '\\n:PATH:%s\\n' \"$PATH\""])
        .stdin(Stdio::null())
        .stderr(Stdio::null())
        .stdout(Stdio::piped())
        .process_group(0)
        .spawn()
        .ok()
        .and_then(|mut child| {
            let until = Instant::now() + Duration::from_secs(6);
            while child.try_wait().ok()?.is_none() {
                if Instant::now() > until {
                    let _ = child.kill();
                    return None;
                }
                std::thread::sleep(Duration::from_millis(50));
            }
            let mut text = String::new();
            child.stdout.take()?.read_to_string(&mut text).ok()?;
            text.lines().find_map(|l| l.strip_prefix(":PATH:")).map(str::to_string)
        });
    found.unwrap_or_else(|| "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin".into())
}

fn on_path(path: &str, name: &str) -> bool {
    env::split_paths(path).any(|d| d.join(name).is_file())
}

pub struct Engine<F: Fn(State)> {
    places: Places,
    tell: F,
    now: Arc<Mutex<State>>,
    orders: Sender<Order>,
    page: Option<Page>,
    child: Option<Child>,
    path: String,
    began: Instant,
    crashes: u32,
}

impl<F: Fn(State)> Engine<F> {
    pub fn new(places: Places, orders: Sender<Order>, tell: F) -> Self {
        let now = Arc::new(Mutex::new(State::Starting));
        Self { places, tell, now, orders, page: None, child: None, path: String::new(), began: Instant::now(), crashes: 0 }
    }

    fn say(&self, state: State) {
        *self.now.lock().unwrap() = state.clone();
        (self.tell)(state);
    }

    /// Shows the setup at the console's address until the server takes over.
    fn show_page(&mut self) -> bool {
        if self.page.is_none() {
            let styles = self.places.bundle.join("brain/maju/web");
            self.page = Page::open(self.places.port, styles, self.now.clone(), self.orders.clone()).ok();
        }
        self.page.is_some()
    }

    fn install(&mut self) -> Result<()> {
        let p = &self.places;
        fs::create_dir_all(&p.home)?;
        self.path = shell_path();
        let step = |step, text: &str| self.say(State::Installing { step, text: text.into() });

        let mark = fs::read_to_string(p.bundle.join("BUILD")).unwrap_or_else(|_| VERSION.into());
        if fs::read_to_string(p.code().join("BUILD")).ok().as_deref() != Some(&mark) {
            step(1, tr("파일을 준비하는 중", "Copying files"));
            let stage = update::stage(&p.home)?;
            let fresh = stage.path().join("app");
            fs::create_dir(&fresh)?;
            for name in ["brain", "skills"] {
                run(Command::new("/usr/bin/ditto").arg(p.bundle.join(name)).arg(fresh.join(name)), |_| ())?;
            }
            fs::write(fresh.join("BUILD"), &mark)?;
            if p.code().try_exists()? {
                if p.code().is_symlink() || !p.code().join("BUILD").is_file() {
                    bail!("{}", p.code().display());
                }
                update::exchange(&fresh, &p.code())?;
            } else {
                fs::rename(&fresh, p.code())?;
            }
        }
        if !p.packages_ready() {
            step(1, tr("Python과 라이브러리를 받는 중", "Downloading Python and libraries"));
            let cache = update::stage(&p.home)?;
            run(
                Command::new(p.bundle.join("uv"))
                    .args(["sync", "--frozen", "--no-dev", "--managed-python", "--project"])
                    .arg(p.code().join("brain"))
                    .env("UV_PROJECT_ENVIRONMENT", p.home.join("venv"))
                    .env("UV_PYTHON_INSTALL_DIR", p.home.join("python"))
                    .env("UV_CACHE_DIR", cache.path())
                    .env("UV_NO_CONFIG", "1")
                    .env_remove("VIRTUAL_ENV"),
                |line| step(1, line),
            )
            .context(tr("라이브러리를 받지 못했어요", "Could not download the libraries"))?;
            fs::copy(p.bundle.join("brain/uv.lock"), p.home.join("venv/installed.lock"))?;
        }
        let tools = p.home.join("platform-tools");
        if !on_path(&self.path, "adb") && !tools.join("adb").exists() {
            step(2, tr("안드로이드 연결 도구를 받는 중", "Downloading Android platform tools"));
            let stage = update::stage(&p.home)?;
            let zip = stage.path().join("platform-tools.zip");
            run(Command::new("/usr/bin/curl").args(["-q", "-fsSL", "--proto", "=https", "--retry", "3", ADB_URL, "-o"]).arg(&zip), |_| ())
                .context(tr("안드로이드 연결 도구를 받지 못했어요", "Could not download the Android platform tools"))?;
            run(Command::new("/usr/bin/ditto").args(["-x", "-k"]).arg(&zip).arg(stage.path()), |_| ())?;
            let unpacked = stage.path().join("platform-tools");
            if !unpacked.join("adb").is_file() || unpacked.is_symlink() || unpacked.join("adb").is_symlink() {
                bail!("platform-tools/adb");
            }
            fs::rename(unpacked, &tools)?;
        }
        self.path = format!("{}:{}", self.path, tools.display());
        Ok(())
    }

    fn launch(&mut self) -> Result<()> {
        let p = &self.places;
        let log = fs::OpenOptions::new().write(true).create(true).truncate(true)
            .mode(0o600).custom_flags(libc::O_NOFOLLOW).open(p.log())?;
        log.set_permissions(fs::Permissions::from_mode(0o600))?;
        // Its own group, so the arm stays held if this app dies. The next launch finds it again.
        let mut command = Command::new(p.python());
        command
            .args(["-m", "maju.server"])
            .args(env::var("MAJU_ARGS").unwrap_or_default().split_whitespace())
            .current_dir(p.code().join("brain"))
            .env("PATH", &self.path)
            .env("MAJU_DATA", p.home.join("data"))
            .env("MAJU_PORT", p.port.to_string())
            .env("MAJU_APK", p.bundle.join("phone/Maju.apk"))
            .env("PYTHONUNBUFFERED", "1")
            .stdin(Stdio::null())
            .stdout(log.try_clone()?)
            .stderr(log)
            .process_group(0);
        self.child = Some(command.spawn()?);
        self.began = Instant::now();
        Ok(())
    }

    fn start(&mut self) -> Result<()> {
        if health(self.places.port).is_some() {
            return Ok(());
        }
        if !self.show_page() {
            bail!("{}", tr("다른 프로그램이 {} 포트를 쓰고 있어요. 그 프로그램을 끄고 다시 켜 주세요", "Another program is using port {}. Quit it, then start again")
                .replace("{}", &self.places.port.to_string()));
        }
        self.install()?;
        self.say(State::Starting);
        self.page = None;
        self.launch()?;
        while health(self.places.port).is_none() {
            if let Some(status) = self.child.as_mut().unwrap().try_wait()? {
                self.child = None;
                bail!("{} ({status})", self.last_words());
            }
            if self.began.elapsed() > Duration::from_secs(120) {
                bail!("{}", tr("서버가 2분 동안 켜지지 않았어요", "The server did not start within two minutes"));
            }
            std::thread::sleep(Duration::from_millis(200));
        }
        Ok(())
    }

    fn last_words(&self) -> String {
        let text = fs::read_to_string(self.places.log()).unwrap_or_default();
        text.lines().rev().find(|l| !l.trim().is_empty()).unwrap_or("").chars().take(200).collect()
    }

    fn listener(&self) -> Option<i32> {
        if let Some(c) = &self.child {
            return Some(c.id() as i32);
        }
        let port = format!("-iTCP:{}", self.places.port);
        let out = Command::new("/usr/sbin/lsof").args(["-nP", "-t", &port, "-sTCP:LISTEN"]).output().ok()?;
        String::from_utf8_lossy(&out.stdout).lines().next()?.parse().ok()
    }

    /// SIGINT makes the server lower the arm first. It is never killed harder than that.
    fn stop(&mut self) -> Result<()> {
        if self.child.is_none() && health(self.places.port).is_none() {
            return Ok(());
        }
        let Some(pid) = self.listener() else { return Ok(()) };
        self.say(State::Stopping);
        unsafe { libc::kill(pid, libc::SIGINT) };
        let until = Instant::now() + Duration::from_secs(45);
        loop {
            let gone = match self.child.as_mut() {
                Some(c) => c.try_wait()?.is_some(),
                None => (unsafe { libc::kill(pid, 0) }) != 0,
            };
            if gone {
                self.child = None;
                return Ok(());
            }
            if Instant::now() > until {
                bail!(
                    "{}",
                    tr(
                        "팔이 아직 안 누웠을 수 있어요. 폰을 손으로 받치고 12V를 뽑아 주세요",
                        "The arm may still be up. Hold the phone, then unplug the 12 V supply"
                    )
                );
            }
            std::thread::sleep(Duration::from_millis(150));
        }
    }

    fn update(&mut self, version: &str) -> Result<()> {
        self.say(State::Updating(version.into()));
        let new = update::fetch(version)?;
        // The old app keeps working until the new one is here and checked.
        self.stop()?;
        update::swap(new)
    }

    fn try_start(&mut self) -> bool {
        match self.start() {
            Ok(()) => true,
            Err(e) => {
                self.say(State::Failed(format!("{e:#}")));
                if self.child.is_none() {
                    self.show_page();
                }
                false
            }
        }
    }

    pub fn work(mut self, orders: Receiver<Order>) {
        let mut up = if self.places.installed() || health(self.places.port).is_some() {
            self.try_start()
        } else {
            let state = if self.show_page() {
                State::NeedsSetup
            } else {
                State::Failed(
                    tr("다른 프로그램이 {} 포트를 쓰고 있어요. 그 프로그램을 끄고 다시 켜 주세요", "Another program is using port {}. Quit it, then start again")
                        .replace("{}", &self.places.port.to_string()),
                )
            };
            self.say(state);
            false
        };
        loop {
            match orders.recv_timeout(Duration::from_secs(1)) {
                Ok(Order::Start) => {
                    self.crashes = 0;
                    up = self.try_start();
                }
                Ok(Order::Update(version)) => match self.update(&version) {
                    Ok(()) => return self.say(State::Stopped),
                    Err(e) => {
                        self.say(State::Failed(format!("{e:#}")));
                        up = up && health(self.places.port).is_some();
                    }
                },
                Ok(order) => match self.stop() {
                    Ok(()) if order == Order::Restart => {
                        self.crashes = 0;
                        up = self.try_start();
                    }
                    Ok(()) => return self.say(State::Stopped),
                    Err(e) => self.say(State::Failed(format!("{e:#}"))),
                },
                Err(RecvTimeoutError::Disconnected) => return,
                Err(RecvTimeoutError::Timeout) => {}
            }
            if !up {
                continue;
            }
            if let Some((phone, arm)) = health(self.places.port) {
                self.say(State::Running { phone, arm });
                if self.began.elapsed() > Duration::from_secs(60) {
                    self.crashes = 0;
                }
                continue;
            }
            // A busy server can miss one check. Only act when the process is really gone.
            let gone = match self.child.as_mut() {
                Some(c) => !matches!(c.try_wait(), Ok(None)),
                None => self.listener().is_none(),
            };
            if gone {
                if self.child.is_none() {
                    // Someone else started that server and turned it off. Leave it off.
                    up = false;
                    self.say(State::Off);
                    continue;
                }
                self.child = None;
                self.crashes += 1;
                if self.crashes > 3 {
                    up = false;
                    self.say(State::Failed(self.last_words()));
                } else {
                    up = self.try_start();
                }
            }
        }
    }
}
