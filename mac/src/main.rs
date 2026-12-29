mod engine;
mod menu;
mod page;
mod panel;
mod update;
mod words;

use engine::{Engine, Order, Places, State};
use gpui::{
    App, AppContext, Bounds, QuitMode, TitlebarOptions, WindowBounds, WindowKind, WindowOptions, px, size,
};
use std::{ffi::c_int, sync::OnceLock};

unsafe extern "C" {
    fn maju_language(tag: *mut u8);
    fn maju_activate_existing() -> bool;
    pub fn maju_login() -> c_int;
    pub fn maju_set_login(on: bool) -> bool;
}

/// Follows the first language in macOS. English when it isn't one of ours.
pub fn tr<'a>(ko: &'a str, en: &'a str) -> &'a str {
    static LANG: OnceLock<String> = OnceLock::new();
    let lang = LANG.get_or_init(|| {
        std::env::var("MAJU_LANG").unwrap_or_else(|_| {
            let mut tag = [0u8; 3];
            unsafe { maju_language(tag.as_mut_ptr()) };
            String::from_utf8_lossy(&tag[..2]).into_owned()
        })
    });
    let row = || words::WORDS.iter().find(|w| w.0 == en);
    match lang.as_str() {
        "ko" => ko,
        "ja" => row().map_or(en, |w| w.1),
        "zh" => row().map_or(en, |w| w.2),
        _ => en,
    }
}

/// Installs, starts, reports and stops without any window. Used by the release check.
fn check(places: Places, first: Order) {
    let (orders, inbox) = std::sync::mpsc::channel();
    let updating = matches!(first, Order::Update(_));
    // MAJU_WAIT leaves the first press to the setup page and keeps the server up afterwards.
    let wait = std::env::var_os("MAJU_WAIT").is_some();
    if !wait {
        orders.send(if updating { Order::Start } else { first.clone() }).unwrap();
    }
    let (tell, states) = std::sync::mpsc::channel();
    let sender = orders.clone();
    std::thread::spawn(move || Engine::new(places, sender, move |s| drop(tell.send(s))).work(inbox));
    let mut last = None;
    for state in states {
        if last.as_ref() != Some(&state) {
            println!("{state:?}");
        }
        match &state {
            State::Running { .. } if !wait && !matches!(last, Some(State::Running { .. } | State::Stopping | State::Updating(_))) => {
                orders.send(if updating { first.clone() } else { Order::Stop }).unwrap()
            }
            State::Failed(_) => std::process::exit(1),
            State::Stopped => return,
            _ => {}
        }
        last = Some(state);
    }
}

pub fn open_panel(cx: &mut App) {
    if let Some(panel) = cx.windows().into_iter().find_map(|w| w.downcast::<panel::Panel>()) {
        cx.activate(true);
        let _ = panel.update(cx, |_, window, _| window.activate_window());
        return;
    }
    let bounds = Bounds::centered(None, size(px(panel::WIDTH), px(panel::HEIGHT)), cx);
    let options = WindowOptions {
        window_bounds: Some(WindowBounds::Windowed(bounds)),
        is_resizable: false,
        kind: WindowKind::Normal,
        titlebar: Some(TitlebarOptions {
            title: None,
            appears_transparent: true,
            traffic_light_position: Some(gpui::point(px(16.), px(16.))),
            ..Default::default()
        }),
        ..Default::default()
    };
    let _ = cx.open_window(options, |window, cx| cx.new(|cx| panel::Panel::new(window, cx)));
    cx.activate(true);
}

fn start_checks<T>(pending: &mut Option<T>, first: bool, state: &State) -> Option<T> {
    if first && !matches!(state, State::Running { .. }) {
        return None;
    }
    pending.take()
}

fn main() {
    let places = Places::find().expect("home folder");
    if std::env::args().any(|a| a == "--check") {
        return check(places, Order::Start);
    }
    if std::env::args().any(|a| a == "--check-update") {
        let version = match update::look() {
            Ok(Some(version)) => version,
            Ok(None) => return println!("No newer Maju release available"),
            Err(e) => {
                eprintln!("Could not check for updates: {e}");
                std::process::exit(1);
            }
        };
        return check(places, Order::Update(version));
    }
    if unsafe { maju_activate_existing() } {
        return;
    }
    let app = gpui_platform::application().with_quit_mode(QuitMode::Explicit);
    app.on_reopen(panel::show);
    app.run(move |cx: &mut App| {
        cx.set_activation_policy(gpui::ActivationPolicy::Accessory);
        let url = places.url();
        let first = !places.installed();
        let (orders, inbox) = std::sync::mpsc::channel();
        let (tell, states) = async_channel::unbounded();
        let sender = orders.clone();
        std::thread::spawn(move || Engine::new(places, sender, move |s| drop(tell.try_send(s))).work(inbox));
        cx.set_global(panel::Robot { state: State::Starting, orders, url, quitting: false, update: None });
        menu::install(cx);
        let (found, news) = async_channel::unbounded();
        cx.spawn(async move |cx| {
            while let Ok(version) = news.recv().await {
                cx.update(|cx| {
                    cx.global_mut::<panel::Robot>().update = version;
                    menu::refresh(cx);
                    cx.refresh_windows();
                });
            }
        })
        .detach();
        cx.spawn(async move |cx| {
            let mut welcome = first;
            let mut checks = Some(found);
            while let Ok(state) = states.recv().await {
                if let Some(sender) = start_checks(&mut checks, first, &state) {
                    std::thread::spawn(move || loop {
                        if sender.try_send(update::look().ok().flatten()).is_err() {
                            return;
                        }
                        std::thread::sleep(std::time::Duration::from_secs(6 * 3600));
                    });
                }
                cx.update(|cx| {
                    let up = matches!(state, State::Running { .. });
                    let setup = state == State::NeedsSetup;
                    let stopped = state == State::Stopped;
                    let failed = matches!(state, State::Failed(_));
                    if cx.global::<panel::Robot>().state != state {
                        cx.global_mut::<panel::Robot>().state = state;
                        menu::refresh(cx);
                        cx.refresh_windows();
                    }
                    if stopped && cx.global::<panel::Robot>().quitting {
                        return cx.quit();
                    }
                    if failed {
                        cx.global_mut::<panel::Robot>().quitting = false;
                        open_panel(cx);
                    }
                    // The same tab turns into the console once the server is up.
                    if (setup || up) && std::mem::take(&mut welcome) {
                        panel::open_console(cx);
                    }
                });
            }
        })
        .detach();
    });
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn fresh_install_waits_for_setup_before_checking_github_once() {
        let mut checks = Some(());
        assert_eq!(start_checks(&mut checks, true, &State::NeedsSetup), None);
        assert_eq!(start_checks(&mut checks, true, &State::Failed("setup".into())), None);
        let running = State::Running { phone: false, arm: String::new() };
        assert_eq!(start_checks(&mut checks, true, &running), Some(()));
        assert_eq!(start_checks(&mut checks, true, &running), None);
        assert_eq!(start_checks(&mut Some(()), false, &State::Starting), Some(()));
    }
}
