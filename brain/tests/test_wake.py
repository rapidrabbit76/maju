import pytest

from maju.wake import called, find


@pytest.mark.parametrize('text, rest', [
    ('헤이 마주', ''), ('마주', ''), ('마주야', ''), ('마 주', ''), ('야 마주 뭐 해?', '뭐 해'), ('야 마주야!', ''), ('헤이, 마주야.', ''), ('해이마주', ''),
    ('Hey 마주, 노래 틀어 줘.', '노래 틀어 줘'), ('마주야, 오늘 날씨 어때?', '오늘 날씨 어때'), ('마주 불 꺼 줘', '불 꺼 줘'),
    ('마주야 하던 일 멈춰', '하던 일 멈춰'), ('마주 한국 시간 알려 줘', '한국 시간 알려 줘'), ('마주, 해 지면 알려 줘', '해 지면 알려 줘'),
    ('마주야 이리 와봐', '이리 와봐'), ('Maju, 안녕', '안녕'), ('마 주야 안녕', '안녕'), ('야마주야 뭐해', '뭐해')])
def test_name_is_heard(text, rest):
    assert called(text) == rest


@pytest.mark.parametrize('text', [
    '', '...', '오늘 저녁 뭐 먹지', '마주하다', '마주친 사람', '마주한 표정', '마주쳤어', '마주 보며 웃었다', '마주 보고 앉자', '마주 보자',
    '마주 앉아 밥 먹자', '마주 서 있다', '마주 치다', '어제 마주 봤어', '왜 이렇게 마주', '괜찮아 마주야', '엄마 나 왔어', '점심 먹었어?', '마중 갈게', '마주칠까', '던져 봐',
    '더 줘', '매주', '마중', '점점 더워', '야 마중', '헤이 엄마', '마주랑 놀았어', '마주가 웃더라', '마주는 어디 갔어?', '내가 어제 마주야라고 부르는 로봇을 봤는데 말이야', '감사합니다'])
def test_other_talk_is_ignored(text):
    assert called(text) is None


MANY = ['자비스', '프라이데이', '마주']


@pytest.mark.parametrize('text, name, rest', [
    ('자비스', '자비스', ''), ('자비스, 불 켜.', '자비스', '불 켜'), ('헤이 자비스 오늘 날씨 어때?', '자비스', '오늘 날씨 어때'), ('자비스야 뭐 해', '자비스', '뭐 해'),
    ('쟈비스 음악 틀어', '자비스', '음악 틀어'), ('Jarvis, 몇 시야?', '자비스', '몇 시야'), ('프라이데이.', '프라이데이', ''), ('프라이 데이 불 꺼', '프라이데이', '불 꺼'),
    ('헤이 Friday, 일정 알려 줘', '프라이데이', '일정 알려 줘'), ('마주야 안녕', '마주', '안녕'), ('헤이 마주', '마주', '')])
def test_any_of_the_names_is_heard(text, name, rest):
    assert find(text, MANY)[0] == name and called(text, MANY) == rest


@pytest.mark.parametrize('text', [
    '서비스가 별로야', '자비로 냈어', '자비스는 영화에 나와', '프라이팬 어디 있어', '프라이드 치킨 먹자', '어제 자비스 봤어', '프라이데이가 금요일이야', '마주 보고', '아 진짜 덥다', ''])
def test_near_words_do_not_count(text):
    assert called(text, MANY) is None


def test_old_name_stops_working_when_removed():
    assert called('마주야 안녕', ['자비스']) is None and called('자비스 안녕') is None
