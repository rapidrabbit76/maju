// 한국어 문장이 열쇠다. 번역이 없으면 한국어가 그대로 나온다.
const {lang, words, names} = await (await fetch('/api/words')).json()
export const languages = names
export {lang}
document.documentElement.lang = lang
document.title = {ko: '마주', ja: 'マジュ', zh: '玛珠'}[lang] || 'Maju'
// tr('글') 또는 tr`글 ${값}`
export function tr(text, ...values) {
  const key = typeof text === 'string' ? text : text.reduce((all, part, i) => all + `{${i - 1}}` + part)
  return values.length ? (words[key] ?? key).replace(/\{(\d+)\}/g, (_, i) => values[i]) : words[key] ?? key
}
