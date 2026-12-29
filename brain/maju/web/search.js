// Page id → [setting label, search terms, visible parent when the setting is hidden].
const sections = {
  talk: [['대화 기억', '대화 지우기 초기화 chat history reset']],
  face: [
    ['자막 표시', '자막 켜기 끄기 subtitles captions'], ['자막 크기', '글자 글씨 폰트 size', '자막 표시'],
    ['자막 배경색', '색상 color', '자막 표시'], ['배경 불투명도', '자막 투명도 opacity', '자막 표시'],
    ['얼굴 종류', '도트 고양이 눈동자 style dot cat'], ['그림 얼굴', 'zip 이미지 팩 import'], ['내 얼굴 만들기', '눈 모양 입 코드 편집 custom'],
    ['화면 방향', '가로 세로 회전 자동 portrait landscape'], ['화면 저절로 닫기', '자동 닫기 시간 팝업 timeout'],
    ['세로 화면 시험'], ['표정', '기분 mood'], ['눈 동작', '깜빡 윙크 wink'], ['몸짓', '모션 끄덕 gesture']
  ],
  voice: [
    ['말하는 방식', '목소리 선택 tts supertonic qwen yuna'], ['ElevenLabs 목소리', '11랩스 일레븐랩스 엘레븐랩스 목소리 찾기', 'ElevenLabs'],
    ['ElevenLabs API 키', '11랩스 일레븐랩스 엘레븐랩스 api key', 'ElevenLabs'], ['말하는 속도', '빠르기 말 빠르기 speech speed'],
    ['목소리 크기', '볼륨 음량 소리 volume'], ['삐쀼 소리와 알림음', '효과음 볼륨 beep'], ['들어보기', '소리 내 보기 시험 test'],
    ['이름을 부르면 대답하기', '호출어 깨우기 마이크 wake word'], ['보고 말하면 대답하기', '시선 gaze'],
    ['말하는 중에 끼어들기', '말 끊기 interrupt'], ['음성인식', '음성인식 모델 받아쓰기 마이크 stt asr scribe']
  ],
  mind: [['이름', '별명 부르는 이름 호칭 name'], ['성격', '말투 프롬프트 persona'], ['먼저 말 걸기', '인사 자동'], ['먼저 말하지 않는 시간', '야간 조용한 시간 수면 예약 방해금지 quiet hours schedule'], ['사는 곳', '날씨 도시 지역 city weather']],
  memory: [['알아서 기억하기', '자동 저장 장기 기억 memory'], ['사람을 찾는 방향', '얼굴 위치 학습 방향 초기화 자리 direction reset'], ['직접 적기', '기억 추가 약속 일정']],
  body: [
    ['고개 돌려보기', '방향 수동 조작'], ['얼굴 따라오기', '얼굴 추적 tracking'], ['일어나는 빠르기', '모터 속도 세우기 기상 stand speed'],
    ['눕는 빠르기', '모터 속도 눕히기 lie speed'], ['따라오는 빠르기', '모터 속도 얼굴 추적 tracking speed'], ['고개 좌우', '회전 각도 yaw'],
    ['몸통 좌우', '회전 각도 어깨 pan'], ['고개 들기', '상하 각도 pitch'], ['팔을 드는 높이', '키 눈높이 height'],
    ['얼굴을 더 꼼꼼히 찾기', '얼굴 인식 카메라 정밀'], ['쓰다듬기', '터치 touch'], ['졸면 깨우기', '졸음 수면'],
    ['손이 가까이 오면 움찔', '근접 센서'], ['톡 치거나 기울이면 반응', '충격 흔들기 센서'], ['어두우면 잠자기', '절전 수면'],
    ['어둡다고 느끼는 밝기', '조도 센서 lux'], ['큰 소리에 놀라기', '마이크 소음 감도'], ['지금 느끼는 것', '센서 배터리 온도 fps']
  ],
  space: [
    ['이동 범위', '팔 경로 높이 방향 미확인 이동 가능 차단 reach motion range'],
    ['공간 감지', '폰 근접 센서 얼굴 거리 모니터링 monitor proximity distance'], ['추적 일시 정지', '보호 위험 차단 재개 guard hold resume'],
    ['팔과 주변', '3d 지도 좌표 위치 얼굴 map landmarks'], ['수동 스캔', '손으로 manual scan'], ['자동 스캔', '탐색 범위 방향 좌우 상하 auto scan coverage'],
    ['금지 구역', '박스 장애물 영역 zone box'], ['보조 폰', '관찰 두 번째 카메라 안드로이드 android usb observer camera']
  ],
  tasks: [['작업할 폴더', '프로젝트 경로'], ['맡긴 일', '작업 목록 중단']],
  agents: [
    ['에이전트 세션', '새 세션 시작 MCP 연결 new session', '말로 시킬 에이전트'], ['재시작 후 대화 이어가기', '세션 복원 resume', '말로 시킬 에이전트'],
    ['말로 시킬 에이전트', 'opencode 오픈코드 claude code 클로드 codex 코덱스 acp 기본 대화 대답하는 ai 말로 작업'],
    ['일할 폴더', '작업 프로젝트 경로 directory', '말로 시킬 에이전트'], ['모델', 'agent model', '말로 시킬 에이전트'],
    ['실행 명령', 'acp', '말로 시킬 에이전트'], ['파일 수정과 명령 실행', '허락 권한 승인 폰에서 물어보기 permission', '말로 시킬 에이전트'],
    ['내 에이전트에서 마주 쓰기', 'mcp 연결 만들기'], ['연결된 에이전트', '연결 끊기 mcp'], ['스킬', 'skill 설치'],
    ['작업 알림판', '알림 훅 hooks opencode claude codex'], ['폰에 보여주기', '작업 알림판'], ['소리 내어 알리기', '작업 알림판 음성'], ['지금 폰 화면', '화면 시험']
  ],
  plugins: [['플러그인 넣기', 'zip 설치 확장 plugin'], ['개발하는 폴더 연결하기', '개발자 경로 reload']],
  llm: [['서비스', 'llm openai anthropic gemini openrouter ollama cliproxy'], ['API 주소', 'url endpoint'], ['API 키', 'llm api key'], ['모델 불러오기', '모델 선택 변경 검색']],
  usage: [['남은 사용량', '크레딧 잔액 잔량 11랩스 elevenlabs credits cliproxy 관리 키'], ['쓴 양', '토큰 사용량 그래프 통계 token usage'], ['모델별', '비용 캐시 입력 출력']],
  device: [['폰', '휴대폰 android adb usb 페어링 앱 설치 pairing'], ['무선으로 쓰기', '와이파이 wifi 무선 연결'], ['팔', '모터 다시 연결 usb'], ['캘리브레이션', '보정 calibration', '팔'], ['모터', '관절 전압 온도'], ['움직이는 방향 확인', '보정 모터'], ['언어', '한국어 영어 일본어 중국어 language'], ['처음 설정 안내', '시작 초기 설정 onboarding']],
  perms: [['말로 팔 움직이기', '모터 허용'], ['인터넷에서 찾아보기', '웹 검색'], ['카메라로 보기', '사진 촬영 camera'], ['말로 이름과 얼굴, 목소리 바꾸기'], ['OpenCode에 작업 맡기기', '오픈코드'], ['폰', '마이크 권한 배터리 카메라 앱 업데이트']],
  account: [['계정 만들기', '회원 가입 로그인'], ['비밀번호 바꾸기', '암호 비번 password', '계정 만들기'], ['OIDC 로그인', 'keycloak sso', '계정 만들기']]
}

const compact = s => s.normalize('NFC').toLowerCase().replace(/[\s._-]+/g, '')
const initials = s => s.replace(/[가-힣]/g, c => 'ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ'[Math.floor((c.charCodeAt(0) - 44032) / 588)])

export function searchSettings(query, pages, translate) {
  const q = compact(query)
  if (!q) return []
  const terms = query.trim().split(/\s+/).map(compact)
  const hits = []
  for (const [page, section] of pages) {
    const aliases = page === 'models' ? '다운로드 내려받기 음성 모델 로컬 qwen asr supertonic' : ''
    for (const [key, extra = '', parent] of [[null, aliases], ...(sections[page] || [])]) {
      const label = key ? translate(key) : section
      const title = compact(label)
      const words = [title, compact(key || ''), compact(section), initials(title)]
      const tags = extra.split(' ').map(compact)
      const provider = key === '말로 시킬 에이전트' && tags.includes(q)
      const score = title === q ? 0 : provider || title.startsWith(q) ? 1 : title.includes(q) || tags.includes(q) ? 2 : 3
      const phrase = /[가-힣]/.test(q) && compact(extra).includes(q)
      if (score < 3 || phrase || terms.every(t => words.some(w => w.includes(t)) || tags.some(w => w.startsWith(t)))) {
        hits.push({page, section, label, score, setting: !!key, parent: parent && translate(parent)})
      }
    }
  }
  return hits.sort((a, b) => a.score - b.score)
}
