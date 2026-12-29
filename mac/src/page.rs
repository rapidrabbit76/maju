//! Holds the console's address while the server can't, so the browser shows the setup from the first second.
use crate::{
    engine::{Order, State},
    panel::{detail, headline, next_step},
    tr,
};
use std::{
    fs,
    io::{Read, Write},
    net::{TcpListener, TcpStream},
    path::PathBuf,
    sync::{
        Arc, Mutex,
        atomic::{AtomicBool, Ordering},
        mpsc::Sender,
    },
    thread::JoinHandle,
    time::Duration,
};

#[derive(Clone)]
struct Desk {
    port: u16,
    styles: PathBuf,
    now: Arc<Mutex<State>>,
    orders: Sender<Order>,
}

/// Gives the port back when dropped.
pub struct Page {
    done: Arc<AtomicBool>,
    thread: Option<JoinHandle<()>>,
}

impl Page {
    pub fn open(port: u16, styles: PathBuf, now: Arc<Mutex<State>>, orders: Sender<Order>) -> std::io::Result<Self> {
        let listener = TcpListener::bind(("127.0.0.1", port))?;
        listener.set_nonblocking(true)?;
        let done = Arc::new(AtomicBool::new(false));
        let (over, desk) = (done.clone(), Desk { port, styles, now, orders });
        let thread = std::thread::spawn(move || {
            while !over.load(Ordering::Relaxed) {
                match listener.accept() {
                    // Browsers open spare connections and leave them silent, so none may hold up the others.
                    Ok((stream, _)) => {
                        let desk = desk.clone();
                        std::thread::spawn(move || desk.answer(stream));
                    }
                    Err(_) => std::thread::sleep(Duration::from_millis(40)),
                }
            }
        });
        Ok(Self { done, thread: Some(thread) })
    }
}

impl Drop for Page {
    fn drop(&mut self) {
        self.done.store(true, Ordering::Relaxed);
        if let Some(thread) = self.thread.take() {
            let _ = thread.join();
        }
    }
}

impl Desk {
    fn answer(&self, mut stream: TcpStream) -> Option<()> {
        stream.set_nonblocking(false).ok()?;
        stream.set_read_timeout(Some(Duration::from_secs(2))).ok()?;
        let (mut head, mut part) = (Vec::new(), [0u8; 2048]);
        while !head.windows(4).any(|w| w == b"\r\n\r\n") {
            let n = stream.read(&mut part).ok()?;
            if n == 0 || head.len() > 16384 {
                return None;
            }
            head.extend_from_slice(&part[..n]);
        }
        let head = String::from_utf8_lossy(&head).to_lowercase();
        let (code, kind, body) = self.reply(&head);
        write!(
            stream,
            "HTTP/1.1 {code}\r\nContent-Type: {kind}\r\nContent-Length: {}\r\nCache-Control: no-store\r\nX-Frame-Options: DENY\r\nConnection: close\r\n\r\n",
            body.len()
        )
        .ok()?;
        stream.write_all(&body).ok()
    }

    fn reply(&self, head: &str) -> (&'static str, &'static str, Vec<u8>) {
        let has = |line: &str| head.lines().any(|l| l == line);
        let ours = ["127.0.0.1", "localhost"].iter().any(|h| has(&format!("host: {h}:{}", self.port)));
        if !ours {
            return ("403 Forbidden", "text/plain", vec![]);
        }
        match head.lines().next().unwrap_or("").rsplit_once(' ').map_or("", |l| l.0) {
            "get /" => ("200 OK", "text/html; charset=utf-8", include_bytes!("setup.html").to_vec()),
            "get /setup.json" => ("200 OK", "application/json", self.state().into_bytes()),
            // Another website can't add this header, so only this page can start the setup.
            "post /start" if has("x-maju: 1") => {
                if next_step(&self.now.lock().unwrap()).is_some() {
                    let _ = self.orders.send(Order::Start);
                }
                ("204 No Content", "text/plain", vec![])
            }
            path @ ("get /web/boltty.css" | "get /web/app.css") => {
                match fs::read(self.styles.join(path.trim_start_matches("get /web/"))) {
                    Ok(css) => ("200 OK", "text/css; charset=utf-8", css),
                    Err(_) => ("404 Not Found", "text/plain", vec![]),
                }
            }
            _ => ("404 Not Found", "text/plain", vec![]),
        }
    }

    fn state(&self) -> String {
        let state = self.now.lock().unwrap().clone();
        serde_json::json!({
            "setup": true,
            "title": headline(&state),
            "text": detail(&state),
            "button": next_step(&state),
            "failed": matches!(state, State::Failed(_)),
            "next": tr("끝나면 이 화면에서 바로 계정을 만들어요.", "When it's done, you create your account right here."),
            "starting": [headline(&State::Starting), &detail(&State::Starting)],
            "closed": tr("마주 앱이 꺼진 것 같아요. 앱을 다시 열어 주세요.", "Maju seems to be closed. Open the app again."),
        })
        .to_string()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn ask(port: u16, head: &str) -> String {
        let mut s = TcpStream::connect(("127.0.0.1", port)).unwrap();
        write!(s, "{head}\r\n\r\n").unwrap();
        let mut text = String::new();
        s.read_to_string(&mut text).unwrap();
        text
    }

    #[test]
    fn only_this_page_starts_the_setup_and_the_port_comes_back() {
        let port = TcpListener::bind("127.0.0.1:0").unwrap().local_addr().unwrap().port();
        let (orders, inbox) = std::sync::mpsc::channel();
        let now = Arc::new(Mutex::new(State::NeedsSetup));
        let page = Page::open(port, "nowhere".into(), now.clone(), orders).unwrap();
        let host = format!("Host: 127.0.0.1:{port}");
        let _silent = TcpStream::connect(("127.0.0.1", port)).unwrap();
        assert!(ask(port, &format!("GET / HTTP/1.1\r\n{host}")).contains("setup.json"));
        assert!(ask(port, "GET / HTTP/1.1\r\nHost: evil.example").contains("403"));
        assert!(ask(port, &format!("POST /start HTTP/1.1\r\n{host}")).contains("404"));
        assert!(crate::engine::health(port).is_none());
        assert!(inbox.try_recv().is_err());
        assert!(ask(port, &format!("POST /start HTTP/1.1\r\n{host}\r\nX-Maju: 1")).contains("204"));
        assert_eq!(inbox.try_recv(), Ok(Order::Start));
        *now.lock().unwrap() = State::Installing { step: 1, text: "torch".into() };
        assert!(ask(port, &format!("GET /setup.json HTTP/1.1\r\n{host}")).contains("torch"));
        ask(port, &format!("POST /start HTTP/1.1\r\n{host}\r\nX-Maju: 1"));
        assert!(inbox.try_recv().is_err());
        drop(page);
        assert!(TcpListener::bind(("127.0.0.1", port)).is_ok());
    }
}
