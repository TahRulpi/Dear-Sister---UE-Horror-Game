"""Dear Sister: chapters, objectives, on-screen text and The Last Goodbye ending.

house_play.Game owns one Story and calls it for every interaction, door lock, catch and frame.
To jump straight to a chapter while testing, set START_CHAPTER (everything before it counts as done).
"""
import random

import unreal

START_CHAPTER = 1
GAME_TITLE = "DEAR SISTER\nUE Horror Game"  # shown when the game starts, before Chapter One
HUD_CLASS = "/Game/HorrorHouse/Story/UI/WBP_StoryHUD.WBP_StoryHUD_C"

CHAPTERS = {
    1: "CHAPTER ONE\nThe Phone Call",
    2: "CHAPTER TWO\nThe House",
    3: "CHAPTER THREE\nWhat Happened to Maya?",
    4: "CHAPTER FOUR\nHe Is Still Here",
    5: "CHAPTER FIVE\nThe Truth",
}

# Placeholder writing where the story gives the idea but not the words.
DIARY = ("MAYA'S DIARY\n"
         "3 March - He's angry all the time now. I hide the bruises when Lena calls.\n"
         "11 March - I sewed the spare key to our bedroom into Mr. Buttons. He never touches my old toys.\n"
         "Last entry - dated two days after she disappeared, in different handwriting: "
         "\"Gone to stay with her sister. Don't look for me.\"")
TEXT = {
    "teddy_key": "Mr. Buttons. There's a hard lump in his back... stitched inside: a small key.",
    "teddy_plain": "Maya's old teddy bear, Mr. Buttons.",
    "bedroom_open": "The key fits. The bedroom door unlocks.",
    "cellar_locked": "Locked. A new padlock, still shiny. He keeps his keys in his study upstairs.",
    "cellar_locked_early": "Locked. The paint around the keyhole is scratched.",
    "cellar_key": "A brass key with a paper tag: CELLAR.",
    "cellar_open": "The cellar door unlocks.",
    "belongings": "Maya's suitcase. Her coat. Her passport. Her wedding ring.\nShe never left this house.",
    "truth": "Maya is already dead.\nHe killed her, and hid the truth down here.\nThe call was Maya - reaching out to her little sister.",
    "confront": "He grabs you. You hold up the recorder.\n\"Everyone will hear what you did to her.\"\nHe staggers back.",
}
OBJECTIVES = {
    1: "Answer the phone.",
    2: "Search the house for Maya.",
    3: "Find out what happened to Maya.",
    4: "He's still here. Find the basement - and don't let him see you.",
    5: "Get out of the house with the evidence. Your car is in the driveway.",
}
CAR = unreal.Vector(1789.0, 1699.0, 100.0)


class Hud:
    """WBP_StoryHUD: centred title cards, subtitles at the bottom, objective top-left, prompt under the crosshair."""

    def __init__(self, world):
        self.world, self.w, self.t = world, None, {}
        self.timers = {"Title": 0.0, "Sub": 0.0}
        try:
            cls = unreal.load_class(None, HUD_CLASS)
            pc = unreal.GameplayStatics.get_player_controller(world, 0)
            self.w = unreal.new_object(cls, outer=pc)
            self.w.add_to_viewport()
            for name in ("Title", "Sub", "Objective", "Prompt", "Dot"):
                self.t[name] = self.w.get_editor_property(name)
        except Exception as e:
            unreal.log_warning("[HorrorHouse] Story HUD unavailable, using screen messages: {}".format(e))
            self.w = None

    def set(self, name, text, seconds=0.0):
        if name in self.timers:
            self.timers[name] = seconds
        if self.w:
            self.t[name].set_text(text)

    def tick(self, dt, prompt, fallback_message):
        for name in self.timers:
            if self.timers[name] > 0.0:
                self.timers[name] -= dt
                if self.timers[name] <= 0.0 and self.w:
                    self.t[name].set_text("")
        if self.w:
            self.t["Prompt"].set_text("" if prompt in ("+", "") else prompt)
            self.t["Dot"].set_text("" if self.timers["Title"] > 0.0 else "+")
        else:
            unreal.SystemLibrary.print_string(self.world, prompt + ("\n" + fallback_message if fallback_message else ""),
                                              True, False, unreal.LinearColor(1, 0.85, 0.85, 1), 0.1, "HorrorHouse")

    def hide_all(self):
        for name in self.t:
            self.set(name, "")


class Story:
    def __init__(self, game, intro=True):
        self.g, self.intro = game, intro
        self.hud = Hud(game.world)
        self.chapter = 0
        self.flags = set()
        self.locks = {"Door_Bedroom": "Locked. Something heavy is pushed against it from inside.",
                      "Door_Cellar": TEXT["cellar_locked_early"],
                      "Door_Hidden": None}
        self.ending = None   # [time, step] while the ending plays
        self.confronted = False
        self.stunned = 0.0
        self.by_label = {}
        for a in unreal.GameplayStatics.get_all_actors_of_class(game.world, unreal.Actor):
            self.by_label.setdefault(a.get_actor_label(), a)
        ghost = self.by_label.get("Story_MayaGhost")
        if ghost:
            ghost.set_actor_hidden_in_game(True)
        light = self.by_label.get("Story_GhostLight")
        if light:
            light.get_component_by_class(unreal.PointLightComponent).set_visibility(False)
        for label in ("Story_CellarKey",):
            if label not in self.by_label:
                unreal.log_warning("[HorrorHouse] {} missing: rebuild the story map".format(label))
        start = max(1, START_CHAPTER)
        if start == 1 and not intro:
            start = 2
        if start > 1:
            self.skip_to(start)
        else:
            self.begin(1)  # the phone call ends by calling advance(): chapter two

    # ---- chapters
    def begin(self, n):
        self.chapter = n
        if n == 1:  # the game's name, then the chapter card, then the phone rings
            self.hud.set("Title", GAME_TITLE, 5.0)
            self.g.later(6.0, lambda: self.show_chapter(1))
            self.g.later(11.5, self.g.phone_call)
            return
        self.show_chapter(n)
        if n == 4:
            self.locks["Door_Cellar"] = TEXT["cellar_locked"]
            if self.g.husband:
                self.g.husband.wake_soon(3.0)
        elif n == 5:
            self.g.later(1.0, lambda: self.hud.set("Sub", TEXT["truth"], 9.0))
            if self.g.husband:
                self.g.husband.wake_soon(0.0)
                self.g.husband.relentless = True

    def show_chapter(self, n):
        self.hud.set("Title", CHAPTERS[n], 5.0)
        self.hud.set("Objective", OBJECTIVES[n])

    def advance(self):
        self.begin(self.chapter + 1)

    def skip_to(self, n):
        """For testing: start at chapter n with everything before it done."""
        done = {3: {"phone", "photo", "mirror"}, 4: {"phone", "photo", "mirror", "diary", "bedroom_key", "recording"},
                5: {"phone", "photo", "mirror", "diary", "bedroom_key", "recording", "cellar_key", "belongings"}}
        self.flags |= done.get(n, set())
        if n >= 3:
            self.locks["Door_Bedroom"] = None
        if n >= 5:
            self.locks["Door_Cellar"] = None
        self.g.entered = n >= 2
        self.g.audio.ambience()
        self.begin(n)

    def restart_chapter3(self):
        """He caught her: everything goes back to how it was when Chapter 3 began.
        (Called while the screen is black; house_play has already put Lena at the front door.)"""
        g = self.g
        g.events = [ev for ev in g.events if ev[1] == g.audio.ambience]  # drop pending tapes and lines
        g.temp_locked.clear()
        self.flags = {"phone", "photo", "mirror"}
        self.confronted = False
        self.locks = {"Door_Bedroom": "Locked. Something heavy is pushed against it from inside.",
                      "Door_Cellar": TEXT["cellar_locked_early"],
                      "Door_Hidden": None}
        for a, label in g.door_list:  # the doors he and she opened swing shut again
            if label in ("Door_Bedroom", "Door_Cellar", "Door_Hidden"):
                g.moving.pop(a.get_name(), None)
                r = a.get_actor_rotation()
                a.set_actor_rotation(unreal.Rotator(roll=r.roll, pitch=r.pitch, yaw=g.doors[a.get_name()][0]), True)
        key = self.by_label.get("Story_CellarKey")
        if key:  # the cellar key is back on his desk
            self.show_key(True)
        if g.husband:
            g.husband.sleep()
        g.entered = True  # no second "you're finally here"
        self.begin(3)
        g.later(5.5, lambda: self.hud.set("Sub", "You wake up at the front door, shaking.\n"
                                                 "Whatever you found is gone. You have to find it again.", 6.0))

    def show_key(self, on):
        key, light = self.by_label.get("Story_CellarKey"), self.by_label.get("Story_CellarKey_Light")
        if key:
            key.set_actor_hidden_in_game(not on)
            key.set_actor_enable_collision(on)
        if light:
            light.get_component_by_class(unreal.PointLightComponent).set_visibility(on)

    def loose_key(self):
        """The cellar key while it still lies on the desk, else None (house_play lets her aim at it loosely)."""
        return None if "cellar_key" in self.flags else self.by_label.get("Story_CellarKey")

    def lock_message(self, label):
        return self.locks.get(label)

    def prompt(self, a, n, label):
        """Prompt text for story objects the house script doesn't know, or None."""
        if label in ("Story_Recorder", "Story_FinalRecorder"):
            return "[E] Play"
        if label == "Story_CellarKey":
            return "[E] Take" if self.chapter >= 4 else "[E] Look"
        if label in ("Story_Belongings", "Story_Belongings_Coat", "Story_Diary"):
            return "[E] Look"
        if n.startswith("SM_TeddyBear") and "Maya" in str(a.get_folder_path()):
            return "[E] Look"
        return None

    # ---- the player pressed E on something; return True if the story handled it
    def use(self, a, n, label):
        g = self.g
        if label == "Story_MayaPhone":
            self.found("phone")
        elif label.startswith("Story_FallenPortrait"):
            self.found("photo")
        elif label == "Story_Diary" and self.chapter >= 3:
            self.hud.set("Sub", DIARY, 12.0)
            self.flags.add("diary")
            self.hud.set("Objective", "Maya hid a key in Mr. Buttons, her old teddy bear.")
            return True
        elif n.startswith("SM_TeddyBear") and "Maya" in str(a.get_folder_path()) and a.get_actor_location().z < 300:
            if "diary" in self.flags and "bedroom_key" not in self.flags:
                self.flags.add("bedroom_key")
                self.locks["Door_Bedroom"] = None
                self.hud.set("Sub", TEXT["teddy_key"], 5.0)
                self.hud.set("Objective", "Open the locked bedroom.")
            else:
                self.hud.set("Sub", TEXT["teddy_plain"], 3.0)
            return True
        elif label == "Story_Recorder":
            if self.chapter == 3 and "recording" not in self.flags:
                self.flags.add("recording")
                self.hud.set("Sub", "A voice recorder. You press play.", 2.0)
                d = g.audio.length("V_Maya_Recording1")
                g.later(1.2, lambda: g.voice("V_Maya_Recording1", a.get_actor_bounds(False)[0]))
                g.later(2.5 + d, self.advance)
            else:
                self.hud.set("Sub", "The tape has run out.", 3.0)
            return True
        elif label == "Story_CellarKey" and self.chapter >= 4:
            self.flags.add("cellar_key")
            self.locks["Door_Cellar"] = None
            self.show_key(False)
            self.g.audio.at("A_Lock_Click", a.get_actor_location(), 0.8, 1.3)
            self.hud.set("Sub", TEXT["cellar_key"], 4.0)
            self.hud.set("Objective", "Get into the cellar.")
            return True
        elif label == "Story_CellarKey":
            self.hud.set("Sub", "A brass key with a paper tag: CELLAR. Why would the cellar need a lock?\nYou leave it on his desk for now.", 5.0)
            return True
        elif label in ("Story_Belongings", "Story_Belongings_Coat"):
            self.flags.add("belongings")
            self.hud.set("Sub", TEXT["belongings"], 6.0)
            if self.chapter == 4:
                self.hud.set("Objective", "There's a tape recorder on the crate.")
            return True
        elif label == "Story_FinalRecorder":
            if self.chapter == 4 and "final" not in self.flags:
                self.flags.add("final")
                self.hud.set("Sub", "Maya's voice recorder. You press play.", 2.0)
                d = g.audio.length("V_Maya_FinalRecording")
                g.later(1.2, lambda: g.voice("V_Maya_FinalRecording", a.get_actor_bounds(False)[0]))
                g.later(2.0 + d, self.advance)
            else:
                self.hud.set("Sub", "You keep the recorder. Everyone will hear her.", 3.0)
            return True
        return False

    def found(self, what):
        self.flags.add(what)
        if self.chapter == 2 and {"phone", "photo", "mirror"} <= self.flags:
            self.g.later(5.5, self.advance)

    def door_opened(self, label):
        if label == "Door_Bedroom" and "bedroom_open" not in self.flags and self.chapter >= 3:
            self.flags.add("bedroom_open")
            self.hud.set("Sub", TEXT["bedroom_open"], 3.0)
            self.hud.set("Objective", "Search the bedroom.")
        if label == "Door_Cellar" and self.chapter == 4:
            self.hud.set("Objective", "Go down into the cellar. Follow the blood.")

    # ---- the husband reached her
    def caught(self):
        """Return True if the story handles it instead of the usual fade-and-reset."""
        if self.chapter == 5 and not self.confronted:
            self.confronted = True
            self.hud.set("Sub", TEXT["confront"], 6.0)
            self.g.audio.play("A_Stinger_Chase", 0.9, 0.8)
            if self.g.husband:
                self.g.husband.stun(9.0)
            return True
        return False

    # ---- every frame
    def tick(self, dt, eye, fwd):
        g = self.g
        if self.chapter == 2 and "mirror" not in self.flags:
            for i in range(3):
                m = self.by_label.get("MirrorWriting_{}".format(i))
                if m is None:
                    continue
                d = m.get_actor_location() - eye
                dist = d.length()
                if dist < 320.0 and (d.x * fwd.x + d.y * fwd.y + d.z * fwd.z) / max(dist, 1.0) > 0.9:
                    self.hud.set("Sub", "Words on the mirror, smeared in something dark.", 3.5)
                    self.found("mirror")
                    break
        p = g.pawn.get_actor_location()
        if self.chapter == 5 and self.ending is None and ((p.x - CAR.x) ** 2 + (p.y - CAR.y) ** 2) ** 0.5 < 420.0:
            self.start_ending()  # she reached the car (it is ~5 m long, so measure in plan from its middle)
        if self.ending is not None:
            self.ending_tick(dt)

    # ---- The Last Goodbye
    def start_ending(self):
        g = self.g
        self.ending = [0.0, 0]
        self.hud.set("Objective", "")
        pc = unreal.GameplayStatics.get_player_controller(g.world, 0)
        pc.set_ignore_move_input(True)
        pc.set_ignore_look_input(True)
        cam = unreal.GameplayStatics.get_player_camera_manager(g.world, 0)
        cam.start_camera_fade(0.0, 1.0, 1.2, unreal.LinearColor(0, 0, 0, 1), True, True)
        if g.husband:
            g.husband.vanish()

    def ending_tick(self, dt):
        g = self.g
        self.ending[0] += dt
        t = self.ending[0]
        steps = [
            (1.4, self.end_window),
            (3.0, lambda: g.voice("V_Maya_ThankYou")),
            (9.5, lambda: self.hud.set("Sub", "Lena turns around.", 3.0)),
            (10.5, self.end_ghost),
            (15.5, self.end_ghost_gone),
            (19.0, lambda: self.fade(0.0, 1.0, 2.0)),
            (21.5, self.end_car),
            (25.0, lambda: (g.audio.play("A_Phone_Ring", 0.8), self.hud.set("Title", "MAYA CALLING...\nUNKNOWN CONNECTION", 7.0))),
            (31.0, lambda: (g.audio.play("A_Phone_Click", 0.9), g.voice("V_Maya_LoveYou"))),
            (36.5, lambda: (g.audio.play("A_Phone_Click", 0.9), self.hud.set("Title", "CALL ENDED", 4.0))),
            (41.0, lambda: self.fade(0.0, 1.0, 3.0)),
            (44.5, lambda: self.hud.set("Title", "THE END", 600.0)),
        ]
        while self.ending[1] < len(steps) and t >= steps[self.ending[1]][0]:
            steps[self.ending[1]][1]()
            self.ending[1] += 1

    def fade(self, a, b, seconds):
        cam = unreal.GameplayStatics.get_player_camera_manager(self.g.world, 0)
        cam.start_camera_fade(a, b, seconds, unreal.LinearColor(0, 0, 0, 1), True, True)

    def view(self, label):
        cam = self.by_label.get(label)
        if cam:
            pc = unreal.GameplayStatics.get_player_controller(self.g.world, 0)
            pc.set_view_target_with_blend(cam, 0.0)

    def end_window(self):
        g = self.g
        # the house goes quiet: his sounds, the heartbeat, the hum of the house
        if g.audio.drone:
            g.audio.drone.fade_out(4.0, 0.0)
        if g.torch:
            g.torch_on = False
            g.torch.set_visibility(False)
        self.view("CAM_Ending_Window")
        self.fade(1.0, 0.0, 2.5)
        self.hud.set("Sub", "", 0.1)

    def end_ghost(self):
        ghost = self.by_label.get("Story_MayaGhost")
        if ghost:
            ghost.set_actor_hidden_in_game(False)
        light = self.by_label.get("Story_GhostLight")
        if light:
            light.get_component_by_class(unreal.PointLightComponent).set_visibility(True)
        self.hud.set("Sub", "For just a moment, Maya is standing in the upstairs window, smiling.", 4.5)

    def end_ghost_gone(self):
        ghost = self.by_label.get("Story_MayaGhost")
        if ghost:
            ghost.set_actor_hidden_in_game(True)
        light = self.by_label.get("Story_GhostLight")
        if light:
            light.get_component_by_class(unreal.PointLightComponent).set_visibility(False)
        for l in self.g.points:  # the house becomes silent and dark
            l.get_component_by_class(unreal.PointLightComponent).set_visibility(False)
        self.hud.set("Sub", "Then the figure disappears. The house becomes silent.", 3.5)

    def end_car(self):
        self.view("CAM_Ending_Car")
        self.fade(1.0, 0.0, 2.5)
        self.hud.set("Sub", "Lena sits in her car, crying.", 3.5)
