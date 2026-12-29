import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {searchSettings} from '../maju/web/search.js'

const pages = [['voice', '목소리와 귀'], ['tasks', '작업'], ['agents', '에이전트'], ['face', '얼굴과 동작'], ['usage', '사용량과 잔량'], ['body', '몸과 감각'], ['space', '공간과 안전'], ['device', '기기와 연결'], ['perms', '권한'], ['plugin-lab', 'Lab']]
const find = q => searchSettings(q, pages, key => key)

test('finds an individual setting by name, alternate spelling or section and keyword', () => {
  for (const [query, page, label] of [
    ['이동 범위', 'space', '이동 범위'],
    ['수동 스캔', 'space', '수동 스캔'], ['자동 스캔', 'space', '자동 스캔'],
    ['새 세션', 'agents', '에이전트 세션'], ['3d 지도', 'space', '팔과 주변'], ['보조 폰', 'space', '보조 폰'],
    ['오픈코드', 'agents', '말로 시킬 에이전트'], ['open CODE', 'agents', '말로 시킬 에이전트'],
    ['자막배경색', 'face', '자막 배경색'], ['자막 투명도', 'face', '배경 불투명도'], ['자막투명도', 'face', '배경 불투명도'],
    ['얼굴추적', 'body', '얼굴 따라오기'], ['엘레븐랩스', 'voice', 'ElevenLabs 목소리'],
    ['잔량', 'usage', '사용량과 잔량'], ['Wi-Fi', 'device', '무선으로 쓰기'],
    ['목소리 속도', 'voice', '말하는 속도'], ['추적 속도', 'body', '따라오는 빠르기'],
    ['음성인식 모델', 'voice', '음성인식'], ['말로 작업', 'agents', '말로 시킬 에이전트'], ['Lab', 'plugin-lab', 'Lab']
  ]) {
    const hit = find(query)[0]
    assert.ok(hit, query)
    assert.equal(hit.page, page, query)
    assert.equal(hit.label, label, query)
  }
})

test('motor speed finds motion settings without speech speed', () => {
  assert.deepEqual(find('모터 속도').map(x => x.label), ['일어나는 빠르기', '눕는 빠르기', '따라오는 빠르기'])
})

test('finds scheduled speech and direction controls without opening the space tab', () => {
  const active = [['mind', '이름과 성격'], ['memory', '기억'], ['body', '몸과 감각']]
  for (const [term, key] of [['야간', '먼저 말하지 않는 시간'], ['quiet hours', '먼저 말하지 않는 시간'], ['방향 초기화', '사람을 찾는 방향']]) {
    assert.equal(searchSettings(term, active, k => k)[0]?.label, key)
  }
  assert.deepEqual(searchSettings('자동 스캔', active, k => k), [])
})

test('matches localized labels, including Korean initial consonants, without duplicate destinations', () => {
  assert.ok(find('ㅈㅁ').some(x => x.label === '자막 크기'))
  for (const lang of ['en', 'ja', 'zh']) {
    const words = JSON.parse(readFileSync(new URL(`../maju/locales/${lang}.json`, import.meta.url)))
    const hits = searchSettings(words['자막 크기'], pages, k => words[k] || k)
    assert.equal(hits[0].label, words['자막 크기'])
    assert.equal(hits[0].page, 'face')
  }
  const results = find('자막').map(x => x.page + ':' + x.label)
  assert.equal(new Set(results).size, results.length)
  assert.deepEqual(find('   '), [])
  assert.deepEqual(find('no-such-setting'), [])
  assert.ok(!find('AI').some(x => x.label === '화면 방향'))
})
