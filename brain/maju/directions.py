"""Face directions relative to the base. No images, identities or per-frame history."""
from dataclasses import astuple, dataclass
import json
import math


RECENT = 5*60
EXPIRE = 30*86400
SAMPLE = 5


@dataclass
class Seat:
    yaw: float
    pitch: float
    weight: float = 0
    hits: float = 0
    attempts: float = 0

    def score(self):
        return self.weight * (1+self.hits)/(2+self.attempts)


def sector(yaw, pitch):
    return round(yaw/15), round(pitch/15)


class Directions:
    def __init__(self):
        self.seats = {}
        self.last = None
        self.sampled = None
        self.revision = self.saved_revision = 0

    @property
    def dirty(self):
        return self.revision != self.saved_revision

    def observe(self, now, angles, drift):
        yaw, pitch = angles
        if not (-170 <= yaw <= 170 and -20 <= pitch <= 75 and math.isfinite(drift)):
            return
        if self.last and now-self.last[0] > EXPIRE:
            self.seats.clear()
        self.last = now, yaw, pitch, 0 if abs(drift) <= 3 else (1 if drift > 0 else -1)
        self.revision += 1
        if self.sampled is not None and now-self.sampled < SAMPLE:
            return
        # Fade by elapsed time and by new observations so a moved desk also adapts within one session.
        elapsed = 0 if self.sampled is None else now-self.sampled
        decay = .97 * .5**(elapsed/(7*86400))
        self.sampled = now
        for key, seat in list(self.seats.items()):
            seat.weight *= decay
            seat.hits *= decay
            seat.attempts *= decay
            if seat.weight < .05:
                del self.seats[key]
        seat = self.seats.setdefault(sector(yaw, pitch), Seat(yaw, pitch))
        seat.weight += 1
        seat.yaw += (yaw-seat.yaw)/seat.weight
        seat.pitch += (pitch-seat.pitch)/seat.weight

    def result(self, angles, found):
        seat = self.seats.get(sector(*angles))
        if seat:
            seat.attempts += 1
            seat.hits += int(found)
            self.revision += 1

    def preferred(self, now, *, frequent_only=False):
        if not self.last or not 0 <= now-self.last[0] <= EXPIRE:
            return None
        if not frequent_only and now-self.last[0] <= RECENT:
            return self.last[1:]
        frequent = (s for s in self.seats.values() if s.weight >= 2)
        best = max(frequent, key=Seat.score, default=None)
        return (best.yaw, best.pitch, 0) if best else None

    def summary(self, now):
        def side(yaw):
            return 'front' if abs(yaw) < 10 else 'left' if yaw > 0 else 'right'

        recent = self.last and 0 <= now-self.last[0] <= RECENT
        frequent = self.preferred(now, frequent_only=True)
        return dict(recent=side(self.last[1]) if recent else None,
                    frequent=side(frequent[0]) if frequent else None)

    def snapshot(self, now, wall):
        if not self.last or now-self.last[0] > EXPIRE:
            return None
        offset = wall-now
        at, *angles = self.last
        return dict(last=[at+offset, *angles], sampled=self.sampled+offset,
                    seats=[astuple(s) for s in self.seats.values()])

    @classmethod
    def restore(cls, raw, now, wall):
        try:
            data = json.loads(raw)
            at, yaw, pitch, drift = data['last']
            sampled, rows = data['sampled'], data['seats']
            if not (0 <= wall-at <= EXPIRE and 0 <= at-sampled <= SAMPLE and drift in (-1, 0, 1)
                    and -170 <= yaw <= 170 and -20 <= pitch <= 75 and 0 < len(rows) <= 161):
                return cls()
            profile = cls()
            profile.last = now-(wall-at), yaw, pitch, drift
            profile.sampled = now-(wall-sampled)
            for row in rows:
                y, p, weight, hits, attempts = row
                if not (-170 <= y <= 170 and -20 <= p <= 75 and 0 < weight <= 34
                        and 0 <= hits <= attempts and math.isfinite(attempts)):
                    return cls()
                profile.seats[sector(y, p)] = Seat(*row)
            return profile
        except (KeyError, TypeError, ValueError, OverflowError, RecursionError):
            return cls()
