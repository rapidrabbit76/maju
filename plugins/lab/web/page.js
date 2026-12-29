// `page` is an empty element. `ui` has the console's own building blocks.
export default function (page, ui) {
  const list = ui.h('section', {class: 'card'}), state = ui.h('p', {class: 'sub'})
  const draw = async data => {
    const now = await ui.ask('counts', data)
    state.textContent = `${now.time} · ${now.state}`
    list.replaceChildren(...(now.counts.length ? now.counts.map(([what, times]) => ui.line(what, null, ui.h('b', {}, String(times)))) : [ui.h('p', {class: 'sub', style: 'padding:14px 0'}, 'Talk to the robot and come back.')]))
  }
  page.append(ui.h('div', {class: 'foot'}, state, ui.h('span', {class: 'push'}), ui.button('Clear', () => draw('clear'))), list)
  draw()
  const timer = setInterval(() => page.isConnected ? draw() : clearInterval(timer), 2000)
}
