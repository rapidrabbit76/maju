//! The menu bar item. It stays while the app runs.
use crate::{
    maju_login, maju_set_login,
    engine::{Order, State},
    open_panel,
    panel::{Robot, detail, headline, install_update, next_step, order, quit, show, take_next_step},
    tr,
};
use gpui::{App, Global};
use objc2::{
    AnyThread, DefinedClass, MainThreadOnly, define_class, msg_send,
    rc::Retained,
    runtime::{AnyObject, Sel},
    sel,
};
use objc2_app_kit::{NSImage, NSMenu, NSMenuItem, NSStatusBar, NSStatusItem, NSVariableStatusItemLength};
use objc2_foundation::{MainThreadMarker, NSData, NSObject, NSSize, NSString, ns_string};

enum Action {
    Next,
    Window,
    Login,
    Restart,
    Update,
    Quit,
}

define_class!(
    #[unsafe(super=NSObject)]
    #[thread_kind=MainThreadOnly]
    #[name="MajuMenuTarget"]
    #[ivars=async_channel::Sender<Action>]
    struct Target;

    impl Target {
        #[unsafe(method(nextStep:))]
        fn next_step(&self, _sender: &AnyObject) { let _ = self.ivars().try_send(Action::Next); }
        #[unsafe(method(openWindow:))]
        fn open_window(&self, _sender: &AnyObject) { let _ = self.ivars().try_send(Action::Window); }
        #[unsafe(method(toggleLogin:))]
        fn toggle_login(&self, _sender: &AnyObject) { let _ = self.ivars().try_send(Action::Login); }
        #[unsafe(method(restartServer:))]
        fn restart_server(&self, _sender: &AnyObject) { let _ = self.ivars().try_send(Action::Restart); }
        #[unsafe(method(installUpdate:))]
        fn install_update(&self, _sender: &AnyObject) { let _ = self.ivars().try_send(Action::Update); }
        #[unsafe(method(quitMaju:))]
        fn quit_maju(&self, _sender: &AnyObject) { let _ = self.ivars().try_send(Action::Quit); }
    }
);

struct MenuBar {
    _item: Retained<NSStatusItem>,
    status: Retained<NSMenuItem>,
    next: Retained<NSMenuItem>,
    login: Retained<NSMenuItem>,
    restart: Retained<NSMenuItem>,
    update: Retained<NSMenuItem>,
    _target: Retained<Target>,
}
impl Global for MenuBar {}

/// 0 means this copy can't register, 1 off, 2 on, 3 waiting for approval in System Settings.
fn at_login() -> i32 {
    unsafe { maju_login() }
}

pub fn refresh(cx: &mut App) {
    let Some(bar) = cx.try_global::<MenuBar>() else { return };
    let state = &cx.global::<Robot>().state;
    let up = matches!(state, State::Running { .. });
    let text = if up { detail(state) } else { headline(state).to_string() };
    bar.status.setTitle(&NSString::from_str(&text));
    let next = next_step(state);
    bar.next.setTitle(&NSString::from_str(next.unwrap_or(tr("콘솔 열기", "Open console"))));
    bar.next.setEnabled(next.is_some());
    bar.next.setToolTip(Some(&NSString::from_str(&detail(state))));
    bar.restart.setEnabled(up);
    let new = cx.global::<Robot>().update.clone();
    bar.update.setHidden(new.is_none());
    bar.update.setEnabled(!matches!(state, State::Updating(_) | State::Stopping | State::Installing { .. }));
    if let Some(version) = new {
        bar.update.setTitle(&NSString::from_str(&tr("{} 업데이트", "Update to {}").replace("{}", &version)));
    }
    let login = at_login();
    bar.login.setEnabled(login != 0);
    bar.login.setState(if login >= 2 { 1 } else { 0 });
}

pub fn install(cx: &mut App) {
    let mtm = MainThreadMarker::new().expect("AppKit main thread");
    let bar = NSStatusBar::systemStatusBar();
    let item = bar.statusItemWithLength(NSVariableStatusItemLength);
    if let Some(button) = item.button(mtm) {
        let data = NSData::with_bytes(include_bytes!("../menu.png"));
        match NSImage::initWithData(NSImage::alloc(), &data) {
            Some(icon) => {
                icon.setSize(NSSize::new(22., 18.));
                icon.setTemplate(true);
                button.setImage(Some(&icon));
            }
            None => button.setTitle(ns_string!("Maju")),
        }
        button.setToolTip(Some(ns_string!("Maju")));
    }
    let menu = NSMenu::new(mtm);
    menu.setAutoenablesItems(false);
    let (sender, events) = async_channel::unbounded();
    let allocated = Target::alloc(mtm).set_ivars(sender);
    // NSMenuItem holds its target weakly, so MenuBar keeps it alive.
    let target: Retained<Target> = unsafe { msg_send![super(allocated), init] };
    let add = |title: &str, action: Option<Sel>, key: &str| unsafe {
        let item = menu.addItemWithTitle_action_keyEquivalent(&NSString::from_str(title), action, &NSString::from_str(key));
        item.setTarget(Some(&target));
        item
    };
    let status = add("Maju", None, "");
    status.setEnabled(false);
    menu.addItem(&NSMenuItem::separatorItem(mtm));
    let next = add("", Some(sel!(nextStep:)), "o");
    add(tr("마주 창 보기", "Show window"), Some(sel!(openWindow:)), "");
    let update = add("", Some(sel!(installUpdate:)), "");
    menu.addItem(&NSMenuItem::separatorItem(mtm));
    let login = add(tr("로그인할 때 켜기", "Start at login"), Some(sel!(toggleLogin:)), "");
    let restart = add(tr("서버 다시 켜기", "Restart server"), Some(sel!(restartServer:)), "");
    menu.addItem(&NSMenuItem::separatorItem(mtm));
    add(tr("팔을 눕히고 끄기", "Lower the arm and quit"), Some(sel!(quitMaju:)), "q");
    item.setMenu(Some(&menu));
    cx.set_global(MenuBar { _item: item, status, next, login, restart, update, _target: target });
    refresh(cx);
    cx.spawn(async move |cx| {
        while let Ok(action) = events.recv().await {
            cx.update(|cx| match action {
                Action::Next => {
                    // Shows how far the setup is, and what it downloads.
                    if !matches!(cx.global::<Robot>().state, State::Running { .. }) {
                        show(cx);
                    }
                    take_next_step(cx);
                }
                Action::Window => open_panel(cx),
                Action::Login => {
                    unsafe { maju_set_login(at_login() < 2) };
                    refresh(cx);
                }
                Action::Restart => order(cx, Order::Restart),
                Action::Update => {
                    open_panel(cx);
                    install_update(cx);
                }
                Action::Quit => quit(cx),
            });
        }
    })
    .detach();
}
