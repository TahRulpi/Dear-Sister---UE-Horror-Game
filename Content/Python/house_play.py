"""Horror House: stairs fix + prototype interaction (works with Play inside the Unreal Editor).

Run once, with Play stopped, in Output Log > Python:
    import house_play; house_play.setup()

In the game:  E = use / pick up / put down    F = flashlight
"""
import math
import random

import unreal

import story_flow

MAP_FULL = "/Game/HorrorHouse/Maps/L_House"
PLAYER_BP = "/Game/FirstPerson/Blueprints/BP_FirstPersonCharacter"
REACH = 280.0        # cm
CAPSULE = 34.0       # cm, player radius that fits doors and stairs
DOOR_SPEED = 170.0   # degrees per second
TORCH = "PlayerFlashlight"

DOORS = ("SM_Door_", "SM_Gate_Leaf")
NOT_DOORS = ("SM_DoorFrame",)
LAMPS = ("SM_TableLamp", "SM_FloorLamp", "SM_Chandelier", "SM_PendantLamp", "SM_WallSconce", "SM_Lantern")
HIDE = ("SM_Wardrobe", "SM_Bed_")  # E: hide inside / under it
CARRY = ("SM_TeddyBear", "SM_PorcelainDoll", "SM_Chair", "SM_Crate", "SM_Painting", "SM_Mirror")
GLOW = {"MI_Bulb": 12.0, "MI_Shade": 3.0, "MI_LampGlass": 6.0}
TEXT = {
    "SM_GrandfatherClock": "The clock has stopped.",
    "SM_Bed_Maya": "Maya's bed. The sheets are still warm.",
    "SM_Bed_Double": "Nobody has slept here for a long time.",
    "SM_Wardrobe": "Something is scratching inside. It won't open.",
    "SM_Dresser": "The drawers are stuck.",
    "SM_Desk": "A child's desk. Tiny marks cover the wood.",
    "SM_ToyShelf": "Old toys. One is missing.",
    "SM_Bookshelf": "Dusty books. No titles.",
    "SM_Fridge": "It isn't plugged in. It is still humming.",
    "SM_Stove": "The pot is warm.",
    "SM_KitchenSink": "The water runs brown, then stops.",
    "SM_WallCabinet": "Empty jars.",
    "SM_KitchenCounter": "One knife is missing from the drawer.",
    "SM_DiningTable": "The table is set for nobody.",
    "SM_Bathtub": "There is a dark ring around the tub.",
    "SM_Toilet": "Better not.",
    "SM_BathSink": "Drip. Drip.",
    "SM_Sideboard": "Locked.",
    "SM_Console": "A layer of dust, and one fresh handprint.",
    "SM_Nightstand": "The drawer is empty.",
    "SM_SideTable": "Just a small table.",
    "SM_Sofa": "The cushions are cold.",
    "SM_Loveseat": "The cushions are cold.",
    "SM_Armchair": "It is turned to face the door.",
    "SM_CoffeeTable": "Nothing useful here.",
    "SM_Car": "The battery is dead.",
    "SM_Fountain": "The water is black.",
    "SM_Well": "You can't see the bottom.",
    "SM_Shed": "The shed is locked.",
    "SM_GardenSwing": "It creaks, but there is no wind.",
}

# Story props and doors are matched by actor label (story_house.py places the props in L_Story).
LABEL_TEXT = {
    "Story_MayaPhone": "Maya's phone. The screen is cracked.\n3 missed calls: Lena.",
    "Story_Diary": "Maya's diary. The last entry is dated two days after she went missing.",
    "Story_Recorder": "A voice recorder. You press play.",
    "Story_FallenPortrait": "A family photo, face down. The glass is smashed.",
    "Story_FallenPortrait2": "Maya, smiling. Someone has scratched out the man beside her.",
}
LOCKED = {
    "Door_Bedroom": "Locked. Something heavy is pushed against it from inside.",
}
# Lights that are dead when the game starts (the lamp goes dark too) and lights that flicker.
DEAD = ("Light_Living_Chandelier2", "Light_Hall_Sconce_E5", "Light_Hall_Sconce_W0",
        "Light_Study2", "Light_UpperHall2", "Light_Pillar_-7.75_-11.75", "Light_Pillar_10_-11.75")
FLICKER = ("Light_Porch", "Light_Hall_Chandelier", "Light_Kitchen_Pendant", "Light_Cellar_A",
           "Light_Maya_Nightstand", "Light_Hall_Sconce_E9", "Light_Pillar_1.5_-11.75")

# ---- the husband (Chapter 4): the "Husband" character that story_house.py places in the cellar.
# Speeds in cm/s, distances in cm, times in seconds. Lena walks at PLAYER_SPEED; when he chases he is a little faster,
# so breaking line of sight and hiding (E on a wardrobe) is how she gets away.
PLAYER_SPEED = 270.0
HUSBAND = dict(
    walk=120.0, hunt=210.0, chase=300.0,       # roaming, investigating a noise, chasing
    see_torch=1800.0, see_dark=900.0,          # how far he sees her with the flashlight on / off
    sense=250.0, fov_cos=0.4,                  # closer than sense he notices her even behind him; otherwise ~130 deg view
    catch=115.0, lose_after=4.0,               # grab distance; seconds out of sight before he gives up the chase
    wake_delay=8.0,                            # seconds after she first examines evidence
    hear_door=1400.0, hear_lamp=800.0,         # how far away he hears a door or a lamp switch
    door_reach=140.0, lock_chance=0.35, lock_time=40.0,
    lights_every=25.0, guard_radius=450.0,     # how often he kills a light near her; how close to the cellar door is "too close"
)
CHECKPOINT = (unreal.Vector(0.0, 120.0, 160.0), -90.0)  # just inside the front door, facing down the hall
HUSBAND_HOME = unreal.Vector(760.0, -1250.0, -160.0)  # cellar: where he sleeps and where he goes back after a catch
# The pantry and the cellar stairs are too tight for the navmesh, so between the house and the cellar he walks this
# route directly: kitchen, pantry, through the cellar door, down the stairs (reversed on the way up).
CELLAR_ROUTE = [(960, -945, 150), (1120, -945, 150), (1280, -930, 150), (1280, -1040, 125), (1280, -1300, -45),
                (1280, -1450, -150), (1240, -1545, -165)]
# ---- sound. Files come from SourceArt/AudioTools/make_audio.py, imported by story_house.import_audio().
AUDIO = "/Game/HorrorHouse/Story/Audio/"
INTRO = True  # Chapter 1: the phone call plays when Play starts (set False to skip it while testing)
SUBTITLES = {
    "V_Call_Maya": "MAYA (whispering, on the phone): Lena... please... you have to save your sister.",
    "V_Call_Stranger": "UNKNOWN VOICE: Don't come here. She's not alone.",
    "V_Maya_FinallyHere": "A WHISPER: Lena... you're finally here.",
    "V_Maya_FinalRecording": "MAYA (recording): Lena, if you're hearing this, I'm sorry. I wanted to see you one last time. "
                             "Please don't let him hurt anyone else.",
    "V_Maya_Recording1": "MAYA (recording): If anyone finds this... he's getting worse. Last night he locked me in the "
                         "cellar again. He says if I ever try to leave... no one will ever find me.",
    "V_Maya_ThankYou": "MAYA: Thank you, little sister. You can go home now.",
    "V_Maya_LoveYou": "MAYA: I love you, little sister.",
}
VOLUME = dict(drone=0.45, creak=0.7, door=0.8, step=0.9, breath=0.55, heart=0.9, stinger=0.9, voice=1.0)
ROOMS = [  # where he wanders; snapped to the navmesh when he wakes
    (0, 0, 160), (0, -900, 160), (-800, -300, 160), (800, -300, 160), (-800, -1300, 160), (700, -1300, 160),
    (1250, -930, 160), (0, -1550, 160), (750, -1300, -160), (300, -1500, -160), (0, -600, 500), (-800, -1300, 500),
    (800, -1300, 500), (-800, -300, 500), (800, -300, 500),
]


def _sub(cls):
    return unreal.get_editor_subsystem(cls)


def _key(name):
    k = unreal.Key()
    k.set_editor_property("key_name", name)
    return k


# ------------------------------------------------------------------ one-time setup
def setup():
    """Fix the stairs, slim the player capsule and add the flashlight. Safe to run again."""
    les = _sub(unreal.LevelEditorSubsystem)
    if les.is_in_play_in_editor():
        unreal.log_error("[HorrorHouse] Stop Play first, then run setup again.")
        return
    world = _sub(unreal.UnrealEditorSubsystem).get_editor_world()
    if world.get_path_name().split(".")[0] != MAP_FULL:
        les.save_current_level()
        les.load_level(MAP_FULL)
    act = _sub(unreal.EditorActorSubsystem)
    torch = None
    for a in act.get_all_level_actors():
        label = a.get_actor_label()
        if label == "U_Slab_StairA":        # ceiling piece that blocked the stairs
            act.destroy_actor(a)
            unreal.log("[HorrorHouse] Stairs: removed the low ceiling piece")
        elif label == TORCH:
            torch = a
    if torch is None:
        torch = act.spawn_actor_from_class(unreal.SpotLight, unreal.Vector(0, 0, -300), unreal.Rotator())
        torch.set_actor_label(TORCH)
        torch.set_folder_path("Lights")
    c = torch.get_component_by_class(unreal.SpotLightComponent)
    c.set_mobility(unreal.ComponentMobility.MOVABLE)
    c.set_intensity_units(unreal.LightUnits.CANDELAS)
    c.set_intensity(45.0)
    c.set_light_color(unreal.LinearColor(1.0, 0.93, 0.8, 1.0))
    c.set_attenuation_radius(1800.0)
    c.set_inner_cone_angle(10.0)
    c.set_outer_cone_angle(24.0)
    c.set_visibility(False)
    if unreal.EditorAssetLibrary.does_asset_exist(PLAYER_BP):
        try:
            cdo = unreal.get_default_object(unreal.EditorAssetLibrary.load_blueprint_class(PLAYER_BP))
            cdo.get_editor_property("capsule_component").set_editor_property("capsule_radius", CAPSULE)
            unreal.EditorAssetLibrary.save_asset(PLAYER_BP, only_if_is_dirty=False)
        except Exception as e:  # also applied each time you press Play
            unreal.log_warning("[HorrorHouse] Player size will be set at Play instead: {}".format(e))
    les.save_current_level()
    start()
    unreal.log("[HorrorHouse] READY - press Play. E = use, F = flashlight")


# ------------------------------------------------------------------ runtime
_handle = None
_game = None


def start():
    global _handle
    if _handle is None:
        _handle = unreal.register_slate_post_tick_callback(_tick)


def stop():
    global _handle
    if _handle is not None:
        unreal.unregister_slate_post_tick_callback(_handle)
        _handle = None


def _tick(dt):
    global _game
    world = _sub(unreal.UnrealEditorSubsystem).get_game_world()
    if world is None:
        _game = None
        return
    try:
        if _game is None or _game.world != world:
            pawn = unreal.GameplayStatics.get_player_pawn(world, 0)
            if pawn is None:
                return
            _game = Game(world, pawn)
        _game.tick(min(dt, 0.1))
    except Exception as e:
        stop()
        unreal.log_error("[HorrorHouse] Interaction stopped: {}".format(e))
        raise


def _mesh_name(a):
    m = a.static_mesh_component.get_editor_property("static_mesh")
    return m.get_name() if m else ""


def _angle(a, b):
    return (a - b + 180.0) % 360.0 - 180.0


class Audio:
    """Plays the imported sounds: one-shots in your head (2D) or at a place in the house (3D), and a few loops."""

    def __init__(self, world):
        self.world, self.cache, self.missing = world, {}, set()
        self.drone = self.heart = self.breath = None
        self.creak_in = random.uniform(15.0, 30.0)

    def get(self, name):
        if name not in self.cache:
            try:  # (EditorAssetLibrary refuses to run during Play; load_asset doesn't)
                s = unreal.load_asset(AUDIO + name)
            except Exception:
                s = None
            if s is None and name not in self.missing:
                self.missing.add(name)
                unreal.log_warning("[HorrorHouse] Missing sound {} (run story_house.import_audio())".format(name))
            self.cache[name] = s
        return self.cache[name]

    def length(self, name):
        s = self.get(name)
        return s.get_editor_property("duration") if s else 0.0

    def play(self, name, volume=1.0, pitch=1.0):
        s = self.get(name)
        if s:
            unreal.GameplayStatics.play_sound2d(self.world, s, volume, pitch)

    def at(self, name, where, volume=1.0, pitch=1.0):
        s = self.get(name)
        if s:
            unreal.GameplayStatics.play_sound_at_location(self.world, s, where, unreal.Rotator(), volume, pitch)

    def loop(self, name, volume):
        s = self.get(name)
        return unreal.GameplayStatics.spawn_sound2d(self.world, s, volume, 1.0, 0.0, None, False, False) if s else None

    def attached(self, name, component, volume):
        s = self.get(name)
        return unreal.GameplayStatics.spawn_sound_attached(s, component, volume_multiplier=volume) if s else None

    def ambience(self):
        if self.drone is None:
            self.drone = self.loop("A_Amb_HouseDrone", VOLUME["drone"])

    def tick(self, dt, game):
        """Now and then the house creaks somewhere near her."""
        if self.drone is None:
            return
        self.creak_in -= dt
        if self.creak_in <= 0.0:
            self.creak_in = random.uniform(18.0, 40.0)
            p = unreal.NavigationSystemV1.get_random_reachable_point_in_radius(self.world, game.pawn.get_actor_location(), 1400.0)
            if p:
                self.at("A_House_Creak_0{}".format(random.randint(1, 5)), p + unreal.Vector(0, 0, 120), VOLUME["creak"],
                        random.uniform(0.85, 1.1))


class Game:
    def __init__(self, world, pawn):
        self.world, self.pawn = world, pawn
        self.keys = {k: [_key(k), False] for k in ("E", "F")}
        self.moving, self.off, self.mids = {}, set(), {}
        self.held = None
        self.torch, self.torch_on = None, False
        self.message, self.message_time = "", 0.0
        find = unreal.GameplayStatics.get_all_actors_of_class
        self.actors = [(a, _mesh_name(a)) for a in find(world, unreal.StaticMeshActor)]
        self.lamps = [(a, n) for a, n in self.actors if n.startswith(LAMPS)]
        self.cone_only = [(a, n) for a, n in self.actors if n.startswith(("SM_Chandelier", "SM_PendantLamp", "SM_WallSconce", "SM_TeddyBear", "SM_PorcelainDoll"))]
        self.points = list(find(world, unreal.PointLight))
        frames = [a for a, n in self.actors if n.startswith("SM_DoorFrame")]
        self.doors = {a.get_name(): self.door_angles(a, n, frames) for a, n in self.actors if self.is_door(n)}
        for a in find(world, unreal.SpotLight):
            if a.get_actor_label() == TORCH:
                self.torch = a.get_component_by_class(unreal.SpotLightComponent)
        cap = pawn.get_component_by_class(unreal.CapsuleComponent)
        if cap and cap.get_unscaled_capsule_radius() > CAPSULE:
            cap.set_capsule_radius(CAPSULE)
        # locked doors start shut
        for a, n in self.actors:
            if self.is_door(n) and a.get_actor_label() in LOCKED:
                r = a.get_actor_rotation()
                a.set_actor_rotation(unreal.Rotator(roll=r.roll, pitch=r.pitch, yaw=self.doors[a.get_name()][0]), True)
        # dead bulbs: switch their lamp off; flickering bulbs: remember their normal brightness
        by_label = {l.get_actor_label(): l for l in self.points}
        for name in DEAD:
            l = by_label.get(name)
            if l is None:
                continue
            p = l.get_actor_location()
            near = [q for q in self.lamps if (q[0].get_actor_bounds(False)[0] - p).length() < 150.0]
            if near:
                lamp = min(near, key=lambda q: (q[0].get_actor_bounds(False)[0] - p).length())[0]
                if lamp.get_name() not in self.off:
                    self.switch(lamp)
            l.get_component_by_class(unreal.PointLightComponent).set_visibility(False)
        self.flicker = []
        for name in FLICKER:
            l = by_label.get(name)
            if l:
                c = l.get_component_by_class(unreal.PointLightComponent)
                self.flicker.append([c, c.intensity, 0.0, 0.0])  # component, base, burst time left, next change
        # chase state
        self.clock = 0.0
        self.temp_locked = {}      # door label -> seconds it stays locked
        self.hidden = None         # (wardrobe, location, control rotation, he saw her get in) while hiding
        self.catching, self.respawned = 0.0, False
        self.door_list = [(a, a.get_actor_label()) for a, n in self.actors if self.is_door(n)]
        move = pawn.get_component_by_class(unreal.CharacterMovementComponent)
        if move:
            move.set_editor_property("max_walk_speed", PLAYER_SPEED)
        self.audio = Audio(world)
        self.events = []           # [seconds from now, function]: timed beats like the phone call
        self.entered = False       # has she stepped into the house yet (Maya's whisper)
        self.husband = None
        for c in find(world, unreal.Character):
            if c != pawn and c.get_actor_label() == "Husband":
                self.husband = Husband(self, c)
        self.story = story_flow.Story(self, INTRO)  # chapters, HUD, the ending

    # ---- story beats with sound
    def later(self, seconds, fn):
        self.events.append([seconds, fn])

    def voice(self, name, where=None):
        """Play a line with its subtitle; returns how long it lasts."""
        (self.audio.at(name, where, VOLUME["voice"]) if where else self.audio.play(name, VOLUME["voice"]))
        d = self.audio.length(name)
        if name in SUBTITLES:
            self.say(SUBTITLES[name], d + 0.5)
        return d

    def phone_call(self):
        """Chapter 1: late at night, an unknown number."""
        a = self.audio
        self.later(0.8, lambda: (a.play("A_Phone_Ring", 0.8), self.say("UNKNOWN NUMBER CALLING...", 6.0)))
        self.later(7.4, lambda: a.play("A_Phone_Click", 0.9))
        d1 = a.length("V_Call_Maya")
        self.later(7.9, lambda: self.voice("V_Call_Maya"))
        self.later(8.4 + d1, lambda: self.voice("V_Call_Stranger"))
        end = 8.6 + d1 + a.length("V_Call_Stranger")
        self.later(end, lambda: (a.play("A_Phone_Click", 0.9),
                                 self.say("CALL ENDED.\nMaya isn't answering. You drive to the old family house.", 6.0)))
        self.later(end + 2.0, a.ambience)
        self.later(end + 6.5, self.story.advance)  # chapter two: the house

    def swing(self, door, goal):
        """Move a door with a creak (the player, or him)."""
        self.moving[door.get_name()] = (door, goal)
        self.audio.at("A_Door_Creak_0{}".format(random.randint(1, 3)), door.get_actor_bounds(False)[0], VOLUME["door"],
                      random.uniform(0.9, 1.1))

    @staticmethod
    def is_door(n):
        return n.startswith(DOORS) and not n.startswith(NOT_DOORS)

    def door_angles(self, a, name, frames):
        """(closed yaw, open yaw). The pivot is the hinge and the leaf points along local +X."""
        p, yaw = a.get_actor_location(), a.get_actor_rotation().yaw
        near = [f.get_actor_location() for f in frames if (f.get_actor_location() - p).length() < 100.0]
        if near:
            t = min(near, key=lambda q: (q - p).length())
            closed = math.degrees(math.atan2(t.y - p.y, t.x - p.x))
        elif name.startswith("SM_Gate_Leaf"):  # the matching leaf shows which way "closed" is
            mates = [b.get_actor_location() for b, n in self.actors if n == name and b != a]
            t = min(mates, key=lambda q: (q - p).length())
            closed = math.degrees(math.atan2(t.y - p.y, t.x - p.x))
        else:  # closet and pantry doors
            closed = round(yaw / 90.0) * 90.0
        closed = round(closed / 90.0) * 90.0
        if abs(_angle(yaw, closed)) > 40.0:
            return closed, yaw
        if a.get_actor_label() == "Door_Hidden":  # into the little room: outwards it would block the way to the stairs
            return closed, closed - 95.0
        centre = unreal.Vector(0.0, -735.0, 0.0)  # middle of the house: open inwards

        def tip(y):
            q = unreal.Vector(p.x + 100 * math.cos(math.radians(y)), p.y + 100 * math.sin(math.radians(y)), 0.0)
            return (q - centre).length()
        return closed, min((closed + 95.0, closed - 95.0), key=tip)

    # ---- every frame
    def pressed(self, pc, name):
        k = self.keys[name]
        down = pc.is_input_key_down(k[0])
        hit = down and not k[1]
        k[1] = down
        return hit

    def say(self, text, seconds=3.0):
        self.message, self.message_time = text, seconds
        if getattr(self, "story", None):
            self.story.hud.set("Sub", text, seconds)

    def tick(self, dt):
        pc = unreal.GameplayStatics.get_player_controller(self.world, 0)
        cam = unreal.GameplayStatics.get_player_camera_manager(self.world, 0)
        if pc is None or cam is None:
            return
        eye, rot = cam.get_camera_location(), cam.get_camera_rotation()
        fwd = unreal.MathLibrary.get_forward_vector(rot)
        use, torch = self.pressed(pc, "E"), self.pressed(pc, "F")
        self.move_doors(dt)
        self.flick(dt)
        self.clock += dt
        for ev in list(self.events):
            ev[0] -= dt
            if ev[0] <= 0.0:
                self.events.remove(ev)
                ev[1]()
        self.audio.tick(dt, self)
        if not self.entered and self.story.chapter in (2, 3):  # Chapter 2: the first step into the hall
            p = self.pawn.get_actor_location()
            if abs(p.x) < 245.0 and p.y < 200.0 and p.z < 300.0:
                self.entered = True
                self.later(1.5, lambda: self.voice("V_Maya_FinallyHere", unreal.Vector(0.0, -950.0, 220.0)))
        for k in list(self.temp_locked):
            self.temp_locked[k] -= dt
            if self.temp_locked[k] <= 0.0:
                del self.temp_locked[k]
        if self.husband:
            self.husband.tick(dt)
        if self.torch:
            if torch and not self.catching:
                self.torch_on = not self.torch_on
                self.torch.set_visibility(self.torch_on)
            if self.torch_on:
                self.torch.set_world_location_and_rotation(eye + fwd * 15.0 + unreal.Vector(0, 0, -12), rot, False, True)
        if self.story.ending is not None:
            prompt = ""
        elif self.catching > 0.0:
            self.catch_tick(dt, pc, cam)
            prompt = ""
        elif self.hidden:
            prompt = "[E] Stop hiding"
            if use:
                self.leave(pc, cam)
        elif self.held:
            self.held[0].set_actor_location(eye + fwd * self.held[1] + unreal.Vector(0, 0, -self.held[2]), False, True)
            prompt = "[E] Put down"
            if use:
                self.drop(eye, fwd)
        else:
            a, n = self.look_at(eye, fwd)
            prompt = self.prompt(a, n) if a else "+"
            if use and a:
                self.use(a, n, pc, cam)
        self.message_time -= dt
        self.story.tick(dt, eye, fwd)
        self.story.hud.tick(dt, "" if self.story.ending is not None else prompt,
                            self.message if self.message_time > 0 else "")

    def trace(self, start, end, ignore):
        hit = unreal.SystemLibrary.line_trace_single(self.world, start, end, unreal.TraceTypeQuery.TRACE_TYPE_QUERY1, True,
                                                     ignore, unreal.DrawDebugTrace.NONE, True)
        if hit is None:
            return None, None
        parts = hit.to_tuple()  # 5 = impact point, 9 = actor
        return parts[9], parts[5]

    def look_at(self, eye, fwd):
        actor, point = self.trace(eye, eye + fwd * REACH, [self.pawn])
        limit = (point - eye).length() + 25.0 if point else REACH
        key = self.story.loose_key()  # small: looking roughly at it is enough
        if key:
            d = key.get_actor_bounds(False)[0] - eye
            dist = d.length()
            if 1.0 < dist < min(limit, REACH) and (d.x * fwd.x + d.y * fwd.y + d.z * fwd.z) / dist > 0.96:
                return key, _mesh_name(key)
        best, score = None, 0.965
        for a, n in self.cone_only:  # these have no collision, so pick them by aim
            d = a.get_actor_bounds(False)[0] - eye
            dist = d.length()
            if 1.0 < dist < min(limit, REACH):
                dot = (d.x * fwd.x + d.y * fwd.y + d.z * fwd.z) / dist
                if dot > score:
                    best, score = (a, n), dot
        if best:
            return best
        if isinstance(actor, unreal.StaticMeshActor):
            n = _mesh_name(actor)
            if self.prompt(actor, n):
                return actor, n
        return None, ""

    def flick(self, dt):
        """Short bursts of stutter, then steady light again."""
        for f in self.flicker:
            c, base = f[0], f[1]
            if f[2] <= 0.0:
                if random.random() < dt * 0.35:  # about one burst every 3 seconds per bulb
                    f[2], f[3] = random.uniform(0.25, 1.2), 0.0
                else:
                    c.set_intensity(base)
                    continue
            f[2] -= dt
            f[3] -= dt
            if f[3] <= 0.0:
                f[3] = random.uniform(0.03, 0.12)
                c.set_intensity(base * random.choice((0.0, 0.05, 0.25, 0.6, 1.0)))
            if f[2] <= 0.0:
                c.set_intensity(base)

    def prompt(self, a, n):
        p = self.story.prompt(a, n, a.get_actor_label())
        if p:
            return p
        if a.get_actor_label() in LABEL_TEXT:
            return "[E] Look"
        if self.is_door(n):
            closed = self.doors[a.get_name()][0]
            return "[E] Open" if abs(_angle(a.get_actor_rotation().yaw, closed)) < 20 else "[E] Close"
        if n.startswith(LAMPS):
            return "[E] Turn on" if a.get_name() in self.off else "[E] Turn off"
        if n.startswith(CARRY):
            return "[E] Pick up"
        if n.startswith(HIDE) and self.husband:
            return "[E] Hide under the bed" if n.startswith("SM_Bed") else "[E] Hide"
        return "[E] Look" if any(n.startswith(k) for k in TEXT) else ""

    def use(self, a, n, pc, cam):
        label = a.get_actor_label()
        here = self.pawn.get_actor_location()
        if self.story.use(a, n, label):
            return
        if label in LABEL_TEXT:
            self.say(LABEL_TEXT[label], 5.0)
            if label == "Story_MayaPhone":
                self.audio.at("A_Phone_Buzz", a.get_actor_bounds(False)[0], 0.8)
            return
        if self.is_door(n):
            closed, opened = self.doors[a.get_name()]
            near_closed = abs(_angle(a.get_actor_rotation().yaw, closed)) < 20
            locked = self.story.lock_message(label)
            if near_closed and locked:
                self.say(locked)
                return
            if near_closed and label in self.temp_locked:
                self.say("Locked. It wasn't locked before.")
                return
            self.swing(a, opened if near_closed else closed)
            if near_closed:
                self.story.door_opened(label)
            if self.husband:
                self.husband.hear(here, HUSBAND["hear_door"])
        elif n.startswith(LAMPS):
            self.switch(a)
            if self.husband:
                self.husband.hear(here, HUSBAND["hear_lamp"])
        elif n.startswith(HIDE) and self.husband:
            self.hide(a, pc, cam, under=n.startswith("SM_Bed"))
        elif n.startswith(CARRY):
            self.pick_up(a)
        else:
            self.say(next(v for k, v in TEXT.items() if n.startswith(k)))

    def move_doors(self, dt):
        for k, (a, goal) in list(self.moving.items()):
            r = a.get_actor_rotation()
            left = _angle(goal, r.yaw)
            step = max(-DOOR_SPEED * dt, min(DOOR_SPEED * dt, left))
            a.set_actor_rotation(unreal.Rotator(roll=r.roll, pitch=r.pitch, yaw=r.yaw + step), True)
            if abs(left - step) < 0.01:
                del self.moving[k]
                if k in self.doors and abs(_angle(goal, self.doors[k][0])) < 1.0:  # just shut
                    self.audio.at("A_Door_Shut", a.get_actor_bounds(False)[0], VOLUME["door"], random.uniform(0.9, 1.05))

    def switch(self, lamp):
        k = lamp.get_name()
        turn_on = k in self.off
        (self.off.discard if turn_on else self.off.add)(k)
        here = lamp.get_actor_bounds(False)[0]
        for l in self.points:  # only lights that belong to this lamp, not to a neighbour
            p = l.get_actor_location()
            owner = min(self.lamps, key=lambda q: (q[0].get_actor_bounds(False)[0] - p).length())[0]
            if owner == lamp and (p - here).length() < 150.0:
                l.get_component_by_class(unreal.PointLightComponent).set_visibility(turn_on)
        comp = lamp.static_mesh_component
        if k not in self.mids:
            self.mids[k] = []
            for i in range(comp.get_num_materials()):
                m = comp.get_material(i)
                if m and m.get_name() in GLOW:
                    mid = comp.create_dynamic_material_instance(i, m)
                    self.mids[k].append((mid, GLOW[m.get_name()]))
        for mid, glow in self.mids[k]:
            mid.set_scalar_parameter_value("Glow", glow if turn_on else 0.0)

    # ---- hiding and getting caught
    def hide(self, spot, pc, cam, under=False):
        """In a wardrobe, or flat on the floor under a bed (eyes just above the floor, looking out)."""
        h = self.husband
        seen = bool(h and h.state == "chase" and self.clock - h.clock_seen < 1.5)  # he watched her get in
        here = self.pawn.get_actor_location()
        eye = cam.get_camera_location().z - here.z  # camera height above the pawn's origin
        self.hidden = (spot, here, pc.get_control_rotation(), seen)
        self.pawn.set_actor_enable_collision(False)
        self.pawn.get_component_by_class(unreal.CharacterMovementComponent).disable_movement()
        c, e = spot.get_actor_bounds(False)
        floor = c.z - e.z
        if under:
            # look out of a long side (the head and foot are solid boards): whichever one faces the open room
            side = unreal.Vector(0, 1, 0) if e.x > e.y else unreal.Vector(1, 0, 0)
            low = unreal.Vector(c.x, c.y, floor + 14.0)

            def view(d):
                _, wall = self.trace(low, low + d * 1500.0, [self.pawn, spot])
                return (wall - low).length() if wall else 1500.0
            if view(side * -1.0) > view(side):
                side = side * -1.0
            at = low + side * (min(e.x, e.y) * 0.45)
            self.pawn.set_actor_location(unreal.Vector(at.x, at.y, floor + 14.0 - eye), False, True)
            look = math.degrees(math.atan2(side.y, side.x))
            pc.set_control_rotation(unreal.Rotator(pitch=4.0, yaw=look, roll=0.0))
            cam.start_camera_fade(0.0, 0.35, 0.4, unreal.LinearColor(0, 0, 0, 1), False, True)
            self.say("You crawl under the bed and hold your breath.", 2.5)
        else:
            self.pawn.set_actor_location(unreal.Vector(c.x, c.y, floor + 100.0), False, True)
            cam.start_camera_fade(0.0, 0.55, 0.4, unreal.LinearColor(0, 0, 0, 1), False, True)
            self.say("You hold your breath.", 2.5)
        pc.set_ignore_move_input(True)

    def leave(self, pc, cam, to=None):
        _, loc, _, _ = self.hidden
        self.hidden = None
        self.pawn.set_actor_location(to or loc, False, True)
        self.pawn.set_actor_enable_collision(True)
        self.pawn.get_component_by_class(unreal.CharacterMovementComponent).set_movement_mode(unreal.MovementMode.MOVE_WALKING)
        pc.reset_ignore_move_input()
        cam.stop_camera_fade()

    def caught(self):
        if self.catching > 0.0 or self.story.ending is not None:
            return
        if self.story.caught():  # chapter five: she confronts him instead
            return
        pc = unreal.GameplayStatics.get_player_controller(self.world, 0)
        cam = unreal.GameplayStatics.get_player_camera_manager(self.world, 0)
        self.catching, self.respawned = 2.6, False
        self.audio.play("A_Caught", VOLUME["stinger"])
        cam.start_camera_fade(0.0, 1.0, 0.35, unreal.LinearColor(0, 0, 0, 1), False, True)
        pc.set_ignore_move_input(True)
        self.say("He found you.", 2.2)

    def catch_tick(self, dt, pc, cam):
        self.catching -= dt
        if not self.respawned and self.catching < 1.8:  # screen is black: put everyone back
            self.respawned = True
            if self.hidden:
                self.leave(pc, cam)
                cam.start_camera_fade(1.0, 1.0, 0.1, unreal.LinearColor(0, 0, 0, 1), False, True)
                pc.set_ignore_move_input(True)
            self.pawn.teleport(CHECKPOINT[0], unreal.Rotator(yaw=CHECKPOINT[1]))
            pc.set_control_rotation(unreal.Rotator(yaw=CHECKPOINT[1]))
            if self.story.chapter >= 4:
                self.story.restart_chapter3()  # caught: back to the start of Chapter 3
            elif self.husband:
                self.husband.reset()
        if self.catching <= 0.0:
            self.catching = 0.0
            cam.start_camera_fade(1.0, 0.0, 1.2, unreal.LinearColor(0, 0, 0, 1), False, False)
            pc.reset_ignore_move_input()
            if self.story.chapter != 3:
                self.say("Don't let him see you.", 3.0)

    def pick_up(self, a):
        centre, half = a.get_actor_bounds(False)
        a.static_mesh_component.set_mobility(unreal.ComponentMobility.MOVABLE)
        collides = a.get_actor_enable_collision()
        a.set_actor_enable_collision(False)
        pivot = centre.z - a.get_actor_location().z
        self.held = (a, 75.0 + max(half.x, half.y), pivot + 15.0, collides)

    def drop(self, eye, fwd):
        a, dist, _, collides = self.held
        _, wall = self.trace(eye, eye + fwd * dist, [self.pawn, a])
        reach = max((wall - eye).length() - 30.0, 10.0) if wall else dist
        spot = eye + fwd * reach
        _, floor = self.trace(spot, spot + unreal.Vector(0, 0, -600), [self.pawn, a])
        if floor is None:
            self.say("There's no room for that here.")
            return
        bottom = a.get_actor_bounds(False)[0].z - a.get_actor_bounds(False)[1].z
        lift = a.get_actor_location().z - bottom
        a.set_actor_location(unreal.Vector(spot.x, spot.y, floor.z + lift), False, True)
        a.set_actor_enable_collision(collides)
        self.held = None


def _dist(a, b):
    return (a - b).length()


def _dist2d(a, b):
    return math.hypot(a.x - b.x, a.y - b.y)


def _below(p):
    """In the cellar (its floor is at -260; the ground floor is at 60)."""
    return p.z < -60.0


class Husband:
    """Maya's husband. Sleeps in the cellar until Lena starts finding evidence, then:
    roam  - wanders the rooms, drifting towards her, killing lights near her and locking doors behind him
    hunt  - walks to a noise she made (a door, a lamp) or to the cellar door when she gets close to it
    chase - runs at her while he can see her; catches her within reach; gives up after losing her for a while
    search- walks to where he last saw her, then goes back to roaming
    """

    def __init__(self, game, actor):
        self.g, self.a = game, actor
        self.ctrl = actor.get_controller()
        if self.ctrl is None:
            actor.spawn_default_controller()
            self.ctrl = actor.get_controller()
        self.move = actor.get_component_by_class(unreal.CharacterMovementComponent)
        self.start = HUSBAND_HOME
        self.state, self.t = "dormant", 0.0
        self.wake_in = None
        self.rooms = []
        self.goal, self.repath = None, 0.0
        self.last_seen, self.clock_seen = None, -99.0
        self.lights_cd, self.guard_cd = HUSBAND["lights_every"], 0.0
        self.opened = []  # [door actor, label, time he opened it]
        self.route, self.route_down, self.after, self.leg_time = [], False, None, 0.0
        self.stride, self.breath, self.heart = 0.0, None, None
        self.relentless, self.stun_left = False, 0.0  # chapter five: he always knows where she is
        cellar = [a for a, label in game.door_list if label == "Door_Cellar"]
        self.cellar_door = cellar[0].get_actor_bounds(False)[0] if cellar else None
        self.show(False)

    # ---- helpers
    def show(self, on):
        self.a.set_actor_hidden_in_game(not on)
        self.a.set_actor_enable_collision(on)
        if on:
            self.move.set_movement_mode(unreal.MovementMode.MOVE_WALKING)
        else:
            if self.ctrl:
                self.ctrl.stop_movement()
            self.move.disable_movement()

    def enter(self, state):
        self.state, self.t = state, 0.0

    def go(self, where, speed, accept=60.0):
        """Walk to a point. Between the house and the cellar, take CELLAR_ROUTE instead of the navmesh."""
        self.move.set_editor_property("max_walk_speed", speed)
        self.goal = where
        me = self.a.get_actor_location()
        down = _below(where)
        if _below(me) != down:
            self.after = (where, accept)
            if self.route and self.route_down == down:
                return  # already on the way; just update where he ends up
            pts = CELLAR_ROUTE if down else list(reversed(CELLAR_ROUTE))
            self.route = [unreal.Vector(*p) for p in pts]
            self.route_down, self.leg_time = down, 0.0
            self.ctrl.move_to_location(self.route[0], 40.0, True, True, True, False, None, True)  # first leg on the navmesh
            return
        self.route = []
        self.ctrl.move_to_location(where, accept, True, True, True, False, None, True)

    def straight_at(self, where):
        """No pathfinding: for when he can see her close by (also gets him into rooms the navmesh misses)."""
        self.route = []
        self.ctrl.move_to_location(where, 20.0, True, False, False, False, None, True)

    def follow_route(self, dt):
        if not self.route:
            return
        self.leg_time += dt
        if _dist2d(self.a.get_actor_location(), self.route[0]) < 45.0 or self.leg_time > 8.0 or \
                (self.leg_time > 0.5 and self.ctrl.get_move_status() == unreal.PathFollowingStatus.IDLE):
            self.route.pop(0)
            self.leg_time = 0.0
            if self.route:
                self.ctrl.move_to_location(self.route[0], 25.0, True, False, False, False, None, True)
            else:
                where, accept = self.after
                self.ctrl.move_to_location(where, accept, True, True, True, False, None, True)

    def arrived(self):
        return not self.route and self.ctrl.get_move_status() == unreal.PathFollowingStatus.IDLE

    def near_her(self, radius):
        p = unreal.NavigationSystemV1.get_random_reachable_point_in_radius(self.g.world, self.g.pawn.get_actor_location(), radius)
        return p

    def can_see(self, me, you, dist):
        if self.g.hidden:
            return False
        if dist > (HUSBAND["see_torch"] if self.g.torch_on else HUSBAND["see_dark"]):
            return False
        if dist > HUSBAND["sense"]:
            f = self.a.get_actor_forward_vector()
            if (f.x * (you.x - me.x) + f.y * (you.y - me.y) + f.z * (you.z - me.z)) / dist < HUSBAND["fov_cos"]:
                return False
        return self.ctrl.line_of_sight_to(self.g.pawn)

    # ---- events from the game
    def wake_soon(self, delay):
        if self.state == "dormant" and self.wake_in is None:
            self.wake_in = delay

    def sleep(self):
        """Back to the very start: hidden in the cellar, asleep, until Chapter 4 wakes him again."""
        self.ctrl.stop_movement()
        self.a.teleport(self.start, unreal.Rotator(yaw=90.0))
        self.route, self.opened, self.goal, self.last_seen = [], [], None, None
        self.wake_in, self.relentless, self.stun_left = None, False, 0.0
        self.lights_cd, self.guard_cd = HUSBAND["lights_every"], 0.0
        for loop in (self.breath, self.heart):
            if loop:
                loop.stop()
        self.breath = self.heart = None
        self.show(False)
        self.state, self.t = "dormant", 0.0

    def wake(self):
        self.rooms = []
        for p in ROOMS:
            q = unreal.NavigationSystemV1.project_point_to_navigation(self.g.world, unreal.Vector(*p), None, None,
                                                                      unreal.Vector(200, 200, 300))
            if q:
                self.rooms.append(q)
        self.show(True)
        self.enter("roam")
        self.g.say("Somewhere below you, a door slams.", 3.5)
        au = self.g.audio
        au.at("A_Door_Shut", self.start, 1.0, 0.8)
        self.breath = au.attached("A_Husband_Breath", self.a.get_editor_property("root_component"), VOLUME["breath"])
        self.heart = au.loop("A_Heartbeat", 0.0)

    def sounds(self, dt, dist):
        """Footsteps as he moves; his breathing; her heartbeat rising as he gets close."""
        speed = self.a.get_velocity().length()
        self.stride += speed * dt
        if self.stride > (125.0 if speed > 250.0 else 95.0):
            self.stride = 0.0
            feet = self.a.get_actor_location() - unreal.Vector(0.0, 0.0, 90.0)
            self.g.audio.at("A_Step_Husband_0{}".format(random.randint(1, 4)), feet,
                            VOLUME["step"] * (1.0 if speed > 250.0 else 0.75), random.uniform(0.92, 1.05))
        if self.heart:
            near = max(0.0, min(1.0, (1500.0 - dist) / 1100.0))
            if self.state == "chase":
                near = max(near, 0.8)
            self.heart.set_volume_multiplier(max(0.001, VOLUME["heart"] * near))
            self.heart.set_pitch_multiplier(1.25 if self.state == "chase" else 1.0)
        if self.breath:
            self.breath.set_volume_multiplier(VOLUME["breath"] * (1.6 if self.state == "chase" else 1.0))

    def stun(self, seconds):
        """She confronted him: he stops dead for a few seconds."""
        self.stun_left = seconds
        self.ctrl.stop_movement()
        self.route = []
        self.enter("search")
        self.last_seen = self.g.pawn.get_actor_location()

    def vanish(self):
        """The ending: he is simply gone."""
        self.ctrl.stop_movement()
        self.route = []
        self.show(False)
        self.state = "gone"
        for loop in (self.breath, self.heart):
            if loop:
                loop.fade_out(2.0, 0.0)

    def hear(self, where, radius):
        if self.state in ("roam", "search", "hunt") and _dist(where, self.a.get_actor_location()) < radius:
            self.enter("hunt")
            self.go(where, HUSBAND["hunt"], 80.0)

    def reset(self):
        """After he catches her: back to the cellar, calm again."""
        self.ctrl.stop_movement()
        self.a.teleport(self.start, unreal.Rotator(yaw=90.0))
        self.enter("roam")
        self.goal, self.last_seen, self.route = None, None, []
        self.lights_cd, self.guard_cd = HUSBAND["lights_every"], 10.0

    # ---- every frame
    def tick(self, dt):
        g = self.g
        if self.state == "dormant":
            if self.wake_in is not None:
                self.wake_in -= dt
                if self.wake_in <= 0.0:
                    self.wake()
            return
        if g.catching > 0.0 or self.ctrl is None or self.state == "gone":
            return
        if self.stun_left > 0.0:
            self.stun_left -= dt
            return
        self.t += dt
        self.repath -= dt
        self.lights_cd -= dt
        self.guard_cd -= dt
        me, you = self.a.get_actor_location(), g.pawn.get_actor_location()
        dist = _dist(you, me)
        self.sounds(dt, dist)
        sees = self.can_see(me, you, dist)
        if sees:
            self.last_seen, self.clock_seen = you, g.clock
            if self.state != "chase":
                self.enter("chase")
                self.repath = 0.0
                g.say("He's seen you. Run.", 2.5)
                g.audio.play("A_Stinger_Chase", VOLUME["stinger"])
        watched_hide = bool(g.hidden and g.hidden[3])
        self.follow_route(dt)
        if self.state == "chase":
            if self.repath <= 0.0:
                self.repath = 0.25
                if (sees or watched_hide) and dist < 700.0 and abs(you.z - me.z) < 120.0:
                    self.move.set_editor_property("max_walk_speed", HUSBAND["chase"])
                    self.straight_at(you)
                else:
                    self.go(you if sees or watched_hide else self.last_seen, HUSBAND["chase"], 40.0)
            reach = HUSBAND["catch"] + (70.0 if watched_hide else 0.0)  # he pulls the wardrobe door open
            if dist < reach and (sees or watched_hide):
                g.caught()
                return
            if not sees and not watched_hide and g.clock - self.clock_seen > HUSBAND["lose_after"]:
                self.enter("search")
                self.go(self.last_seen, HUSBAND["hunt"], 80.0)
        elif self.state in ("search", "hunt"):
            if self.arrived() or self.t > 12.0:
                if self.state == "search":
                    g.say("The footsteps stop.", 2.5)
                self.enter("roam")
                self.goal = None
        elif self.state == "roam":
            if self.cellar_door and self.guard_cd <= 0.0 and _dist(you, self.cellar_door) < HUSBAND["guard_radius"]:
                self.guard_cd = 30.0  # she is too close to his secret: he comes to check
                self.enter("hunt")
                self.go(self.cellar_door, HUSBAND["hunt"], 120.0)
            elif self.relentless and (self.goal is None or self.arrived() or self.t > 5.0):
                self.t = 0.0
                self.go(you, HUSBAND["hunt"], 80.0)  # chapter five: he heads straight for her
            elif self.goal is None or self.arrived() or self.t > 25.0:
                target = self.near_her(900.0) if (random.random() < 0.5 and dist < 2500.0) else None
                if target is None and self.rooms:
                    target = random.choice(self.rooms)
                if target is not None:
                    self.t = 0.0
                    self.go(target, HUSBAND["walk"])
            self.kill_light(me, dist)
        self.open_doors(me)
        self.lock_behind(me, you)

    def kill_light(self, me, dist):
        if self.lights_cd > 0.0 or dist > 1500.0:
            return
        g = self.g
        for lamp, _ in g.lamps:
            if lamp.get_name() not in g.off and _dist(lamp.get_actor_bounds(False)[0], me) < 350.0:
                g.switch(lamp)
                g.audio.at("A_Light_Pop", lamp.get_actor_bounds(False)[0], 1.0)
                g.say("The lights go out.", 2.5)
                self.lights_cd = HUSBAND["lights_every"]
                return

    def open_doors(self, me):
        g = self.g
        for a, label in g.door_list:
            key = a.get_name()
            if key in g.moving:
                continue
            if label == "Door_Hidden" and self.state != "chase":
                continue  # he keeps his secret shut
            closed, opened = g.doors[key]
            if abs(_angle(a.get_actor_rotation().yaw, closed)) < 20.0 and _dist(a.get_actor_bounds(False)[0], me) < HUSBAND["door_reach"]:
                g.swing(a, opened)  # he has every key
                g.temp_locked.pop(label, None)
                self.opened.append([a, label, g.clock])

    def lock_behind(self, me, you):
        g = self.g
        for rec in list(self.opened):
            a, label, when = rec
            centre = a.get_actor_bounds(False)[0]
            if g.clock - when < 2.0 or _dist(centre, me) < 250.0:
                continue
            self.opened.remove(rec)
            if label == "Door_Cellar" and g.story.lock_message(label):
                g.swing(a, g.doors[a.get_name()][0])  # he never leaves his cellar open for her
                continue
            if self.state == "roam" and _dist(centre, you) < 1200.0 and _dist(centre, you) > 200.0 \
                    and random.random() < HUSBAND["lock_chance"] and label not in LOCKED:
                g.swing(a, g.doors[a.get_name()][0])
                g.temp_locked[label] = HUSBAND["lock_time"]
                g.later(0.9, lambda c=centre: g.audio.at("A_Lock_Click", c, 1.0))
                g.say("A key turns in a lock.", 2.5)
