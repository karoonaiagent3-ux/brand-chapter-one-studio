"""Turns a toon.json shot list + voice timings into frames."""
from __future__ import annotations

import math
import re

from PIL import Image

from . import overlays as O
from .backgrounds import PAPER, bg_frame
from .chars import build_cast, geo, hand_pos, pose_arms, FEET_Y, SPRITE_W
from .shotlist import REF

PAD_IN, GAP, PAD_OUT, TAIL = 0.3, 0.16, 0.22, 1.0
FADE = 0.15
FEET = 1600  # actors stand just in front of the floor line (y 1500)


class Timeline:
    def __init__(self, spec: dict, durations: dict[str, float]):
        self.spec = spec
        self.seg: dict[str, tuple[float, float]] = {}
        self.shots: list[tuple[float, float, dict]] = []
        t = 0.0
        for sh in spec["shots"]:
            s0 = t
            t += PAD_IN
            for sid in sh["segments"]:
                self.seg[sid] = (t, t + durations[sid])
                t += durations[sid] + GAP
            t += PAD_OUT
            self.shots.append((s0, t, sh))
        s0, s1, sh = self.shots[-1]
        self.shots[-1] = (s0, s1 + TAIL, sh)
        self.total = self.shots[-1][1]

    def ref(self, r, shot_span) -> float:
        s0, s1 = shot_span
        if isinstance(r, (int, float)):
            return s0 + float(r)
        m = REF.match(str(r))
        base, dot_end, sign, num, pct = m.groups()
        if base == "shot":
            a, b = s0, s1
            t = s0
        elif base == "end":
            a, b = s0, s1
            t = s1
        else:
            a, b = self.seg[base]
            t = b if dot_end else a
        if num:
            v = float(num) * ((b - a) / 100 if pct else 1)
            t += v if sign == "+" else -v
        return t

    def talking(self, t: float) -> bool:
        return any(a <= t < b for a, b in self.seg.values())


class Renderer:
    def __init__(self, spec: dict, durations: dict[str, float], captions: list[dict], label: str):
        self.tl = Timeline(spec, durations)
        self.cast = build_cast(spec.get("cast", {}))
        self.captions = captions
        self.label = label
        self.hook = spec.get("hook")

    # -------------------------------------------------------------- actors
    def _actor(self, fr, a, t, span, tint):
        tl = self.tl
        t_from = tl.ref(a.get("from", "shot"), span)
        t_until = tl.ref(a.get("until", "end"), span)
        if not (t_from <= t < t_until):
            return
        spec = self.cast[a["who"]]
        seed = sum(map(ord, a["who"])) % 17
        x = float(a.get("x", 540))
        y = float(a.get("y", FEET))
        sc = float(a.get("scale", 1.0))
        moving, run, move_lt = False, False, 0.0
        enter = a.get("enter")
        if enter in ("left", "right"):
            dur = float(a.get("enter_dur", 1.3))
            lt = t - t_from
            k = O.ease(lt / dur)
            x0 = -150 if enter == "left" else 1230
            x = x0 + (x - x0) * k
            if lt < dur:
                moving, move_lt = True, lt
        for mv in a.get("moves", []):
            t0 = tl.ref(mv.get("at", "shot"), span)
            dur = float(mv.get("dur", 1.5))
            if t >= t0:
                k = O.ease((t - t0) / dur)
                x = x + (float(mv["x"]) - x) * k
                if t < t0 + dur:
                    moving, run, move_lt = True, bool(mv.get("run")), t - t0
        # pose state from the track
        state = {"pose": "idle", "mood": "calm", "face": a.get("face", 0), "hold": None, "hand": "right"}
        pose_t0 = t_from
        for tr in a.get("track", []):
            t0 = tl.ref(tr.get("at", "shot"), span)
            if t >= t0:
                if "pose" in tr and tr["pose"] != state["pose"]:
                    pose_t0 = t0
                for k_ in ("pose", "mood", "face", "hold", "hand"):
                    if k_ in tr:
                        state[k_] = tr[k_]
        pose_name = ("run" if run else "walk") if moving else state["pose"]
        lt = move_lt if moving else t - pose_t0
        arms = pose_arms(pose_name, t, lt)
        pose = {"blink": ((t + seed * 1.37) % 3.3) < 0.12, "bob": 4 * math.sin(t * 2.4 + seed),
                "mood": state["mood"], "face": state["face"], "mouth": 0}
        pose.update(arms)
        if moving and state["face"] == 0:
            pose["face"] = 1 if (enter == "left" or (a.get("moves") and float(a["moves"][0]["x"]) > float(a.get("x", 540)))) else -1
        talk = a.get("talk", a["who"] == "chap")
        if talk and tl.talking(t) and pose.get("mouth") != "o":
            pose["mouth"] = 1 if math.sin(t * 2 * math.pi * 4.4) > -0.2 else 0
        if a.get("peek"):
            k = O.ease((t - t_from) / 0.4)
            O.peek(fr, spec, pose, x, k, tint)
            return
        O.place(fr, spec, pose, x, y, sc, tint)
        if state["hold"]:
            side = 1 if state["hand"] == "right" else -1
            hx, hy = hand_pos(spec, pose, side)
            fx, fy = x - SPRITE_W / 2 * sc + hx * sc, y - FEET_Y * sc + hy * sc
            O.PROPS[state["hold"]](fr, fx + side * 20 * sc, fy - 40 * sc, 0.95 * sc)
        if a.get("label"):
            text = spec.get("label", a["who"].title()) if a["label"] is True else str(a["label"])
            ts = t_from + (float(a.get("enter_dur", 1.3)) if enter in ("left", "right") else 0.2)
            k = min(O.ease((t - ts) / 0.25), 1 - O.ease((t - ts - 2.6) / 0.3))
            g = geo(spec)
            top = g["head"][1] - g["r"] - (100 if spec.get("kind") == "chap" else 20)
            O.tag(fr, text, x, y - (FEET_Y - top) * sc, k)

    # -------------------------------------------------------------- overlays
    def _overlays(self, fr, sh, t, span, tint):
        tl = self.tl
        ovs = sh.get("overlays", [])
        chips = [o for o in ovs if o["type"] == "chip"]
        for o in ovs:
            t0 = tl.ref(o.get("at", "shot"), span)
            if o["type"] == "chip":
                nxt = [tl.ref(c.get("at", "shot"), span) for c in chips if tl.ref(c.get("at", "shot"), span) > t0]
                t1 = tl.ref(o["until"], span) if "until" in o else (min(nxt) if nxt else span[1])
            else:
                t1 = tl.ref(o.get("until", "end"), span)
            if not (t0 <= t < t1):
                continue
            k = O.ease((t - t0) / 0.3)
            typ = o["type"]
            if typ == "hook":
                self._head["title"] = o["lines"]
                self._head["k_title"] = O.ease((t - t0) / 0.35)
            elif typ == "focus":
                O.focus(fr, o["x"], o["y"], o.get("r", 120), O.ease((t - t0) / 0.6))
            elif typ == "dim":
                O.dim(fr, o["x0"], o["x1"], o["y"], o.get("text"), O.ease((t - t0) / 0.5))
            elif typ == "board":
                ks = O.ease((t - tl.ref(o["strike"], span)) / 0.35) if "strike" in o else 0
                kn = O.ease((t - tl.ref(o["reveal"], span)) / 0.4) if "reveal" in o else (1.0 if o.get("new") and "strike" not in o else 0)
                O.board(fr, o.get("x", 540), o.get("y", 760), o["text"], k, new=o.get("new"), k_strike=ks, k_new=kn,
                        sub=o.get("sub"), scale=o.get("scale", 1.0), color=o.get("color", "warm"))
            elif typ == "tag":
                dur = float(o.get("dur", 2.6))
                O.tag(fr, o["text"], o["x"], o["y"], min(k, 1 - O.ease((t - t0 - dur) / 0.3)))
            elif typ == "prop":
                O.PROPS[o["kind"]](fr, o["x"], o["y"], o.get("scale", 1.0))
            elif typ == "ball":
                pts = o["path"]
                per = float(o.get("period", 1.6))
                lt = t - t0
                n = len(pts) - 1
                i = int(lt / per) % n
                p = (lt % per) / per
                (xa, ya), (xb, yb) = pts[i], pts[i + 1]
                O.ball(fr, xa + (xb - xa) * p, ya + (yb - ya) * p - math.sin(p * math.pi) * float(o.get("height", 160)))
            elif typ == "marks":
                O.marks(fr, o.get("text", "?"), o["points"], t, t0)
            elif typ == "portrait":
                O.portrait(fr, self.cast[o["who"]], o["x"], o["y"], o.get("caption"))
            elif typ == "crack":
                O.crack(fr, o.get("x", 540), o.get("y", 1230))
            elif typ == "crowd":
                spec = self.cast[o["who"]]
                for i in range(int(o.get("n", 5))):
                    kx = O.ease((t - t0 - float(o.get("stagger", 0.15)) * i) / 0.4)
                    if kx > 0:
                        seed = 7 + i
                        pose = {"blink": ((t + seed * 1.37) % 3.3) < 0.12, "bob": 4 * math.sin(t * 2.4 + seed),
                                "face": o.get("face", 0), "mood": "calm", "la": (14, 6), "ra": (14, 6)}
                        O.place(fr, spec, pose, o.get("x", 640) + i * o.get("dx", 75), o.get("y", 1440) + (1 - kx) * 40,
                                o.get("scale", 0.42), tint)
        for o in chips:
            t0 = tl.ref(o.get("at", "shot"), span)
            nxt = [tl.ref(c.get("at", "shot"), span) for c in chips if tl.ref(c.get("at", "shot"), span) > t0]
            t1 = tl.ref(o["until"], span) if "until" in o else (min(nxt) if nxt else span[1])
            if t0 <= t < t1:
                self._head["label"] = o["text"]
                self._head["k_label"] = O.ease((t - t0) / 0.3)

    # -------------------------------------------------------------- frame
    def frame(self, t: float) -> Image.Image:
        tl = self.tl
        for s0, s1, sh in tl.shots:
            if s0 <= t < s1:
                break
        span = (s0, s1)
        bg = sh["bg"]
        fr = bg_frame(bg, t - s0, s1 - s0)
        tint = None
        si = next(i for i, x in enumerate(tl.shots) if x[0] == s0)
        title = sh.get("title")
        self._head = {"label": sh.get("label"), "k_label": 1.0, "title": title,
                      "k_title": O.ease((t - s0 - 0.15) / 0.35) if title else 0.0}
        O.auto_crosshairs(fr, seed=si * 7 + 3, n=int(sh.get("crosshairs", 3)))
        # actors drawn back to front: smaller scale (further away) first, then by list order
        actors = sorted(enumerate(sh.get("actors", [])), key=lambda ia: (ia[1].get("y", FEET), ia[0]))
        # cracks, crowds and portraits sit behind the actors
        back = [o for o in sh.get("overlays", []) if o["type"] in ("crack", "crowd", "portrait")]
        front = [o for o in sh.get("overlays", []) if o["type"] not in ("crack", "crowd", "portrait")]
        self._overlays(fr, dict(sh, overlays=back), t, span, tint)
        for _, a in actors:
            self._actor(fr, a, t, span, tint)
        self._overlays(fr, dict(sh, overlays=front), t, span, tint)
        h = self._head
        O.header(fr, h["label"], h["k_label"], h["title"], h["k_title"])
        for c in self.captions:
            if c["start"] <= t < c["end"]:
                O.sub_bar(fr, c["lines"])
        for s0_, s1_, _ in tl.shots:
            for edge in (s0_, s1_):
                dd = abs(t - edge)
                if dd < FADE and 0 < edge < tl.total:
                    fr.alpha_composite(Image.new("RGBA", fr.size, PAPER[:3] + (int(255 * (1 - dd / FADE)),)))
        return fr.convert("RGB")
