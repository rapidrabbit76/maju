use crate::{
    open_panel,
    engine::{Order, State},
    tr,
};
use gpui::{
    App, Context, FontWeight, Global, IntoElement, Render, SharedString, Window, WindowAppearance, div, prelude::*, px,
    rgb,
};
use std::sync::mpsc::Sender;

pub const WIDTH: f32 = 420.;
pub const HEIGHT: f32 = 500.;

pub struct Robot {
    pub state: State,
    pub orders: Sender<Order>,
    pub url: String,
    pub quitting: bool,
    /// A newer version waiting on GitHub.
    pub update: Option<String>,
}
impl Global for Robot {}

pub fn order(cx: &mut App, order: Order) {
    let _ = cx.global::<Robot>().orders.send(order);
}

pub fn open_console(cx: &mut App) {
    let url = cx.global::<Robot>().url.clone();
    cx.open_url(&url);
}

/// Opening the app again brings up the browser when there is something to see there.
pub fn show(cx: &mut App) {
    match cx.global::<Robot>().state {
        State::NeedsSetup | State::Installing { .. } | State::Running { .. } => open_console(cx),
        _ => open_panel(cx),
    }
}

/// The one thing to do next, for the first item in the menu bar. None while Maju is busy.
pub fn next_step(state: &State) -> Option<&'static str> {
    match state {
        State::NeedsSetup => Some(tr("준비 시작", "Set up")),
        State::Failed(_) | State::Stopped | State::Off => Some(tr("다시 켜기", "Start again")),
        State::Running { .. } => Some(tr("콘솔 열기", "Open console")),
        _ => None,
    }
}

pub fn take_next_step(cx: &mut App) {
    let state = cx.global::<Robot>().state.clone();
    match state {
        State::Running { .. } => open_console(cx),
        _ if next_step(&state).is_some() => order(cx, Order::Start),
        _ => {}
    }
}

/// Lowers the arm first. The app quits when the engine says it has stopped.
pub fn quit(cx: &mut App) {
    if matches!(cx.global::<Robot>().state, State::Stopped | State::Off | State::NeedsSetup) {
        return cx.quit();
    }
    cx.global_mut::<Robot>().quitting = true;
    order(cx, Order::Stop);
}

/// Downloads the new version, lowers the arm, swaps the app and opens it again.
pub fn install_update(cx: &mut App) {
    if let Some(version) = cx.global::<Robot>().update.clone() {
        cx.global_mut::<Robot>().quitting = true;
        order(cx, Order::Update(version));
    }
}

pub fn headline(state: &State) -> &'static str {
    match state {
        State::NeedsSetup => tr("마주를 준비할까요?", "Set up Maju"),
        State::Installing { .. } => tr("준비하는 중이에요", "Setting up"),
        State::Starting => tr("켜는 중이에요", "Starting"),
        State::Running { .. } => tr("켜져 있어요", "Maju is running"),
        State::Stopping => tr("팔을 눕히는 중이에요", "Lowering the arm"),
        State::Updating(_) => tr("업데이트하는 중이에요", "Updating Maju"),
        State::Stopped | State::Off => tr("꺼져 있어요", "Maju is off"),
        State::Failed(_) => tr("켜지 못했어요", "Something went wrong"),
    }
}

pub fn detail(state: &State) -> String {
    match state {
        State::NeedsSetup => tr(
            "Python과 라이브러리, 폰을 연결할 Google 안드로이드 플랫폼 도구를 받아요. 약 1.5GB가 필요하고, 시작하면 Google의 이용약관에 동의하는 거예요.",
            "This downloads Python, its libraries and Google's Android platform tools, about 1.5 GB on disk. By continuing you accept Google's terms for those tools.",
        )
        .into(),
        State::Installing { step, text } => format!("{step}/2  {text}"),
        State::Starting => tr("서버와 콘솔을 켜고 있어요.", "Starting the server and the console.").into(),
        State::Running { phone, arm } => {
            let phone = if *phone { tr("폰 연결됨", "Phone connected") } else { tr("폰 연결 안 됨", "No phone yet") };
            let arm = match arm.as_str() {
                "absent" => tr("팔 연결 안 됨", "No arm yet"),
                "resting" => tr("팔 누워 있음", "Arm resting"),
                "fault" => tr("팔 멈춤", "Arm stopped"),
                "standing" => tr("팔 서 있음", "Arm standing"),
                _ => tr("팔 움직이는 중", "Arm moving"),
            };
            format!("{phone}, {arm}")
        }
        State::Stopping => tr("다 누울 때까지 12V를 뽑지 마세요.", "Keep the 12 V supply plugged in until it's down.").into(),
        State::Updating(_) => tr("새 버전을 받은 다음 팔을 눕히고 앱을 다시 열어요.", "Downloading the new version. The arm lies down, then Maju opens again.").into(),
        State::Stopped | State::Off => tr("다시 켜면 콘솔을 열 수 있어요.", "Start it again to open the console.").into(),
        State::Failed(why) => why.clone(),
    }
}

pub struct Panel;

impl Panel {
    pub fn new(window: &mut Window, cx: &mut Context<Self>) -> Self {
        cx.observe_window_appearance(window, |_, _, cx| cx.notify()).detach();
        cx.observe_global::<Robot>(|_, cx| cx.notify()).detach();
        Self
    }
}

fn eyes(state: &State) -> impl IntoElement {
    let (wide, tall) = match state {
        State::Running { .. } | State::Installing { .. } | State::Starting => (58., 74.),
        State::Failed(_) => (58., 26.),
        _ => (62., 12.),
    };
    let eye = move || div().w(px(wide)).h(px(tall)).rounded(px(f32::min(wide, tall) * 0.36)).bg(rgb(0xf0eefb));
    div()
        .h(px(170.))
        .w_full()
        .rounded(px(22.))
        .bg(rgb(0x000000))
        .flex()
        .items_center()
        .justify_center()
        .gap(px(54.))
        .child(eye())
        .child(eye())
}

impl Render for Panel {
    fn render(&mut self, window: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let dark = matches!(window.appearance(), WindowAppearance::Dark | WindowAppearance::VibrantDark);
        let (page, ink, muted, plain) =
            if dark { (0x1e1e1f, 0xf4f4f5, 0xb2b2b6, 0x38383a) } else { (0xf6f6f7, 0x1e1e20, 0x606065, 0xe4e4e6) };
        let state = cx.global::<Robot>().state.clone();
        let button = |id: &'static str, text: &str, strong: bool| {
            div()
                .id(id)
                .h(px(40.))
                .px(px(18.))
                .flex()
                .items_center()
                .rounded(px(20.))
                .cursor_pointer()
                .text_size(px(14.))
                .font_weight(FontWeight::SEMIBOLD)
                .bg(rgb(if strong { 0xffc400 } else { plain }))
                .text_color(rgb(if strong { 0x1e1e20 } else { ink }))
                .hover(|s| s.opacity(0.85))
                .active(|s| s.opacity(0.7))
                .child(SharedString::from(text.to_string()))
        };
        let mut row = div().flex().flex_wrap().gap(px(8.));
        row = match &state {
            State::NeedsSetup => row.child(
                button("setup", tr("준비 시작", "Set up"), true).on_click(cx.listener(|_, _, _, cx| order(cx, Order::Start))),
            ),
            State::Running { .. } => row
                .child(button("open", tr("콘솔 열기", "Open console"), true).on_click(cx.listener(|_, _, _, cx| open_console(cx))))
                .child(button("quit", tr("끄기", "Quit"), false).on_click(cx.listener(|_, _, _, cx| quit(cx)))),
            State::Failed(_) | State::Stopped | State::Off => row
                .child(button("retry", tr("다시 켜기", "Start again"), true).on_click(cx.listener(|_, _, _, cx| order(cx, Order::Start))))
                .child(button("quit", tr("끄기", "Quit"), false).on_click(cx.listener(|_, _, _, cx| quit(cx)))),
            _ => row,
        };
        let update = cx.global::<Robot>().update.clone().filter(|_| !matches!(state, State::Updating(_) | State::Stopping | State::Installing { .. }));
        if let Some(version) = update {
            let text = tr("{} 업데이트", "Update to {}").replace("{}", &version);
            row = row.child(button("update", &text, false).on_click(cx.listener(|_, _, _, cx| install_update(cx))));
        }
        div()
            .size_full()
            .bg(rgb(page))
            .text_color(rgb(ink))
            .font_family(".SystemUIFont")
            .px(px(28.))
            .pt(px(56.))
            .pb(px(28.))
            .flex()
            .flex_col()
            .gap(px(14.))
            .child(eyes(&state))
            .child(div().pt(px(8.)).text_size(px(24.)).font_weight(FontWeight::BOLD).child(headline(&state)))
            .child(
                div().text_size(px(14.)).line_height(px(21.)).text_color(rgb(muted)).child(SharedString::from(detail(&state))),
            )
            .child(div().flex_1())
            .child(row)
            .child(div().text_size(px(12.)).text_color(rgb(muted)).child(tr(
                "창을 닫아도 상태 막대에 남아 있어요.",
                "Closing this window keeps Maju in the menu bar.",
            )))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use gpui::{HeadlessAppContext, size};
    use std::sync::Arc;

    #[test]
    fn every_state_draws() {
        let mut ctx = HeadlessAppContext::with_platform(
            Arc::new(gpui_platform_apple::AppleTextSystem::new()),
            Arc::new(()),
            gpui_platform::current_headless_renderer,
        );
        let (orders, inbox) = std::sync::mpsc::channel();
        ctx.update(|cx| {
            cx.set_global(Robot { state: State::NeedsSetup, orders, url: "http://127.0.0.1:8420".into(), quitting: false, update: Some("0.0.9".into()) })
        });
        let window = ctx.open_window(size(px(WIDTH), px(HEIGHT)), |window, cx| cx.new(|cx| Panel::new(window, cx))).unwrap();
        for (name, state) in [
            ("setup", State::NeedsSetup),
            ("installing", State::Installing { step: 1, text: "Downloading torch (75.8MiB)".into() }),
            ("running", State::Running { phone: true, arm: "resting".into() }),
            ("updating", State::Updating("0.0.9".into())),
            ("failed", State::Failed("Could not download the libraries: error sending request".into())),
        ] {
            ctx.update(|cx| {
                cx.global_mut::<Robot>().state = state;
                cx.refresh_windows();
            });
            ctx.run_until_parked();
            let image = ctx.capture_screenshot(window.into()).unwrap();
            assert!(image.pixels().any(|p| p[0] == 0 && p[1] == 0 && p[2] == 0));
            if let Ok(dir) = std::env::var("MAJU_SHOTS") {
                image.save(std::path::Path::new(&dir).join(format!("mac_{name}.png"))).unwrap();
            }
        }
        let source = [include_str!("engine.rs"), include_str!("panel.rs"), include_str!("menu.rs"), include_str!("update.rs"), include_str!("page.rs")].concat();
        for (en, ..) in crate::words::WORDS {
            assert!(source.contains(&format!("\"{en}\"")), "unused: {en}");
        }
        for (state, sent) in [
            (State::NeedsSetup, Ok(Order::Start)),
            (State::Off, Ok(Order::Start)),
            (State::Starting, Err(std::sync::mpsc::TryRecvError::Empty)),
        ] {
            ctx.update(|cx| {
                cx.global_mut::<Robot>().state = state;
                take_next_step(cx);
            });
            assert_eq!(inbox.try_recv(), sent);
        }
        ctx.update(install_update);
        assert_eq!(inbox.try_recv(), Ok(Order::Update("0.0.9".into())));
        ctx.update(quit);
        assert_eq!(inbox.try_recv(), Ok(Order::Stop));
        assert!(ctx.update(|cx| cx.global::<Robot>().quitting));
    }
}
