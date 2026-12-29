#!/bin/zsh
# ./robot on      켜기 (팔은 "세우기"를 눌러야 선다)
# ./robot off     팔을 눕히고 끄기
# ./robot status  상태
# ./robot reset-login  콘솔 계정 지우기 (비밀번호를 잊었을 때)
cd "${0:A:h}/brain" || exit 1
umask 077
port=${MAJU_PORT:-8420}
[[ $port == <1-65535> ]] || { echo 'MAJU_PORT: 1–65535'; exit 1; }
url=http://127.0.0.1:$port
running() {
    local listener
    listener=$(lsof -nP -tiTCP@127.0.0.1:"$port" -sTCP:LISTEN 2>/dev/null) || return 1
    [[ $listener == <-> ]] || return 1
    [[ $(lsof -a -p "$listener" -d cwd -Fn 2>/dev/null | tail -1) == "n${PWD:A}" ]] || return 1
    [[ $(ps -p "$listener" -o command=) == *' -m maju.server' ]] || return 1
    server_pid=$listener
}
case "$1" in
  on)
    running && { echo "이미 켜져 있어요. $url"; exit }
    if lsof -nP -tiTCP:"$port" -sTCP:LISTEN >/dev/null; then echo "다른 프로그램이 $port 포트를 쓰고 있어요."; exit 1; fi
    mkdir -p data
    [[ ! -L data && ! -L data/server.log ]] || exit 1
    touch data/server.log && chmod 600 data/server.log || exit 1
    # 따로 떼어 켜야 터미널을 닫아도 팔을 든 채로 남는다.
    perl -MPOSIX -e 'POSIX::setsid(); exec @ARGV' uv run --frozen python -m maju.server > data/server.log 2>&1 < /dev/null &
    launcher=$!
    for i in {1..40}; do
      running && curl -q --noproxy '*' -fsS -m 1 "$url/api/health" >/dev/null 2>&1 && { echo "켰어요. 콘솔: $url"; exit }
      kill -0 "$launcher" 2>/dev/null || break
      sleep .5
    done
    echo "켜지 못했어요."; tail -3 data/server.log; exit 1 ;;
  off)
    running || { echo "이 폴더에서 시작한 서버를 찾지 못했어요. 팔의 상태를 확인하세요."; exit 1; }
    echo "팔을 눕히는 중이에요. 다 누울 때까지 12V를 뽑지 마세요."
    kill -INT "$server_pid" || exit 1
    for i in {1..60}; do kill -0 "$server_pid" 2>/dev/null || { echo "서버가 종료됐어요. 팔이 완전히 내려갔는지 확인하세요."; exit }; sleep .5; done
    echo "30초가 지나도 안 꺼졌어요. 폰을 손으로 받치고 12V를 뽑으세요."; exit 1 ;;
  reset-login)
    if pgrep -f ' -m maju\.server( |$)' >/dev/null; then echo "먼저 실행 중인 마주 서버를 종료해 주세요."; exit 1; fi
    [[ ! -L data && -z $MAJU_DATA ]] || { echo "기본 데이터 폴더에서만 초기화할 수 있어요."; exit 1; }
    rm -f data/account.json data/sessions.json
    echo "콘솔 계정을 지웠어요. 다시 켜면 새로 만들 수 있어요." ;;
  *) running && echo "켜져 있어요. $url" || echo "이 폴더에서 시작한 서버를 찾지 못했어요." ;;
esac
