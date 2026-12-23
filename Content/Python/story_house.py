"""Dear Sister: story dressing, kept in its own map so a house rebuild never wipes it.

L_Story is the map you play. It loads L_House inside it (always loaded) and adds on top:
the boarded-up cellar door in the kitchen, blood, writing on the mirrors, Maya's phone,
diary and voice recorder, and smashed family photos.

Output Log > Python:
    import story_house; story_house.build_story()     create / refresh L_Story

Everything placed here is tagged "StoryGen" and replaced on the next build_story().
Actors you add to L_Story yourself are left alone. Positions are Unreal centimetres.
"""
import math
import os
import random

import unreal

ROOT = "/Game/HorrorHouse"
MAP_HOUSE = ROOT + "/Maps/L_House"
MAP_STORY = ROOT + "/Maps/L_Story"
STORY = ROOT + "/Story"
TAG = "StoryGen"
CUBE = "/Engine/BasicShapes/Cube"
GAME_MODE = "/Game/FirstPerson/Blueprints/BP_FirstPersonGameMode"

EAL = unreal.EditorAssetLibrary
MEL = unreal.MaterialEditingLibrary
MP = unreal.MaterialProperty


def sub(cls):
    return unreal.get_editor_subsystem(cls)


def log(msg):
    unreal.log("[HorrorHouse] " + msg)


def put(obj, **props):
    for name, value in props.items():
        try:
            obj.set_editor_property(name, value)
        except Exception as e:
            unreal.log_warning("[HorrorHouse] {}.{} not set: {}".format(type(obj).__name__, name, e))


# ------------------------------------------------------------------ materials
def material_instance(name, parent, tint=None, rough=None, glow=None):
    path = "{}/Materials/{}".format(STORY, name)
    mi = EAL.load_asset(path) if EAL.does_asset_exist(path) else unreal.AssetToolsHelpers.get_asset_tools().create_asset(
        name, STORY + "/Materials", unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    MEL.set_material_instance_parent(mi, EAL.load_asset(ROOT + "/Materials/" + parent))
    if tint:
        MEL.set_material_instance_vector_parameter_value(mi, "Tint", unreal.LinearColor(*tint, 1.0))
    if rough is not None:
        MEL.set_material_instance_scalar_parameter_value(mi, "Roughness", rough)
    if glow is not None:
        MEL.set_material_instance_scalar_parameter_value(mi, "Glow", glow)
    MEL.update_material_instance(mi)
    return mi


def blood_material():
    """Deferred decal: a soft round mask broken up by world-space noise, so no two stains look alike."""
    path = STORY + "/Materials/M_BloodDecal"
    if EAL.does_asset_exist(path):
        return EAL.load_asset(path)
    m = unreal.AssetToolsHelpers.get_asset_tools().create_asset("M_BloodDecal", STORY + "/Materials", unreal.Material, unreal.MaterialFactoryNew())
    put(m, material_domain=unreal.MaterialDomain.MD_DEFERRED_DECAL, blend_mode=unreal.BlendMode.BLEND_TRANSLUCENT)

    def ex(cls, x, y, **props):
        e = MEL.create_material_expression(m, cls, x, y)
        put(e, **props)
        return e

    uv = ex(unreal.MaterialExpressionTextureCoordinate, -1000, 0)
    centre = ex(unreal.MaterialExpressionConstant2Vector, -1000, 120, r=0.5, g=0.5)
    mask = ex(unreal.MaterialExpressionSphereMask, -800, 40, attenuation_radius=0.5, hardness_percent=30.0)
    MEL.connect_material_expressions(uv, "", mask, "A")
    MEL.connect_material_expressions(centre, "", mask, "B")
    noise = ex(unreal.MaterialExpressionNoise, -800, 250, scale=0.03, quality=2, levels=5, turbulence=True,
               output_min=0.0, output_max=1.0)
    both = ex(unreal.MaterialExpressionMultiply, -600, 120)
    MEL.connect_material_expressions(mask, "", both, "A")
    MEL.connect_material_expressions(noise, "", both, "B")
    amount = ex(unreal.MaterialExpressionScalarParameter, -600, 300, parameter_name="Amount", default_value=2.8)
    strong = ex(unreal.MaterialExpressionMultiply, -400, 160)
    MEL.connect_material_expressions(both, "", strong, "A")
    MEL.connect_material_expressions(amount, "", strong, "B")
    clamp = ex(unreal.MaterialExpressionSaturate, -250, 160)
    MEL.connect_material_expressions(strong, "", clamp, "")
    MEL.connect_material_property(clamp, "", MP.MP_OPACITY)
    colour = ex(unreal.MaterialExpressionVectorParameter, -400, -150, parameter_name="Color",
                default_value=unreal.LinearColor(0.085, 0.004, 0.003, 1.0))
    MEL.connect_material_property(colour, "", MP.MP_BASE_COLOR)
    wet = ex(unreal.MaterialExpressionConstant, -400, -40, r=0.22)
    MEL.connect_material_property(wet, "", MP.MP_ROUGHNESS)
    MEL.recompile_material(m)
    return m


BLOOD_COLOR = (0.04, 0.0025, 0.002)  # near-black red: dried at the edges, only reads red under a light


def blood_instance():
    path = STORY + "/Materials/MI_Story_Blood"
    master = blood_material()
    mi = EAL.load_asset(path) if EAL.does_asset_exist(path) else unreal.AssetToolsHelpers.get_asset_tools().create_asset(
        "MI_Story_Blood", STORY + "/Materials", unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    MEL.set_material_instance_parent(mi, master)
    MEL.set_material_instance_vector_parameter_value(mi, "Color", unreal.LinearColor(*BLOOD_COLOR, 1.0))
    MEL.update_material_instance(mi)
    return mi


# ------------------------------------------------------------------ map
def open_story_map():
    les = sub(unreal.LevelEditorSubsystem)
    if EAL.does_asset_exist(MAP_STORY):
        les.load_level(MAP_STORY)
    elif not les.new_level(MAP_STORY):
        raise RuntimeError("Could not create " + MAP_STORY)
    world = sub(unreal.UnrealEditorSubsystem).get_editor_world()
    if unreal.GameplayStatics.get_streaming_level(world, "L_House") is None:
        unreal.EditorLevelUtils.add_level_to_world(world, MAP_HOUSE, unreal.LevelStreamingAlwaysLoaded)
    les.set_current_level_by_name("L_Story")  # new actors go into L_Story, never L_House
    if les.get_current_level() != story_level(world):
        raise RuntimeError("Could not make L_Story the current level")
    put(world.get_world_settings(), default_game_mode=EAL.load_blueprint_class(GAME_MODE))
    return world


def story_level(world):
    return next(l for l in unreal.EditorLevelUtils.get_levels(world) if l.get_outermost().get_name() == MAP_STORY)


def clear_generated(world):
    persistent = story_level(world)
    act = sub(unreal.EditorActorSubsystem)
    old = [a for a in act.get_all_level_actors() if TAG in [str(t) for t in a.tags] and a.get_level() == persistent]
    if old:
        act.destroy_actors(old)
    return len(old)


def place(what, loc, rot=(0, 0, 0), scale=None, label="", folder="Story", collide=True, mats=None):
    """rot is (pitch, yaw, roll) in degrees."""
    act = sub(unreal.EditorActorSubsystem)
    r = unreal.Rotator(pitch=rot[0], yaw=rot[1], roll=rot[2])
    v = unreal.Vector(*loc)
    a = act.spawn_actor_from_class(what, v, r) if isinstance(what, type) else act.spawn_actor_from_object(what, v, r)
    if a is None:
        raise RuntimeError("Could not place " + label)
    if scale:
        a.set_actor_scale3d(unreal.Vector(*scale))
    if label:
        a.set_actor_label(label)
    a.set_folder_path(folder)
    a.set_editor_property("tags", [unreal.Name(TAG)])
    if isinstance(a, unreal.StaticMeshActor):
        c = a.static_mesh_component
        if not collide:
            c.set_collision_profile_name("NoCollision")
        for i, mi in enumerate(mats or []):
            c.set_material(i, mi)
    return a


# ------------------------------------------------------------------ dressing
# Floor trail from Maya's phone in the hall, through the kitchen, to the cellar door; (x, y, width, length, yaw)
TRAIL = [
    (25, -150, 38, 38, 0), (60, -480, 22, 60, 30), (120, -640, 20, 42, 10), (205, -760, 22, 44, 60),
    (300, -815, 24, 46, 80), (400, -900, 32, 32, 0), (560, -950, 20, 52, 95), (800, -975, 24, 60, 90),
    (1050, -985, 20, 46, 85), (1250, -975, 42, 42, 0),
]
# Smears on walls; (x, y, z, height, width, yaw) - yaw points into the wall
WALL_BLOOD = [
    (224, -760, 135, 70, 45, 0),      # hall, east wall: a hand dragged down
    (-224, -470, 115, 90, 30, 180),   # hall, west wall
    (1300, -990, 150, 60, 30, -90),   # cellar door
]
CELLAR_BLOOD = [(750, -1450, 70, 70, 0), (700, -1370, 30, 55, 40), (520, -1250, 26, 40, 70),
                (1050, -1500, 22, 45, 10), (1150, -1550, 24, 40, 30), (1195, -1585, 30, 30, 0)]  # ...to the hidden room
MIRRORS = [  # (x, y, z, yaw, text)  text sits 1.5 cm in front of each mirror
    (251.5, 100, 222, 0, "YOU'RE\nFINALLY HERE"),     # Maya's room
    (-600, -861.5, 217, -90, "HE NEVER\nLEFT"),       # bedroom
    (218.5, -1400, 227, 180, "FIND ME\nBELOW"),       # bathroom
]


def add_blood(mat):
    def decal(loc, rot, depth, w, h, label, folder):
        d = place(unreal.DecalActor, loc, rot, label=label, folder=folder)
        c = d.decal
        c.set_decal_material(mat)
        put(c, decal_size=unreal.Vector(depth, w, h))
        c.set_fade_screen_size(0.0)

    for i, (x, y, w, l, yaw) in enumerate(TRAIL):
        decal((x, y, 61), (-90, yaw, 0), 12, w, l, "Blood_Trail_{:02d}".format(i), "Story/Blood")
    for i, (x, y, z, h, w, yaw) in enumerate(WALL_BLOOD):
        decal((x, y, z), (0, yaw, 0), 15, w, h, "Blood_Wall_{:02d}".format(i), "Story/Blood")
    for i, (x, y, w, l, yaw) in enumerate(CELLAR_BLOOD):
        decal((x, y, -259), (-90, yaw, 0), 12, w, l, "Blood_Cellar_{:02d}".format(i), "Story/Blood")


def add_mirror_writing():
    for i, (x, y, z, yaw, text) in enumerate(MIRRORS):
        a = place(unreal.TextRenderActor, (x, y, z), (0, yaw, 0), label="MirrorWriting_{}".format(i), folder="Story/Mirrors")
        c = a.text_render
        c.set_text(text)
        c.set_world_size(9.0)
        c.set_text_render_color(unreal.Color(r=160, g=10, b=8, a=255))
        h = getattr(unreal, "HorizTextAligment", None)
        v = getattr(unreal, "VerticalTextAligment", None)
        if h and v:
            put(c, horizontal_alignment=h.EHTA_CENTER, vertical_alignment=v.EVRTA_TEXT_CENTER)


def add_props(cube):
    black = EAL.load_asset(ROOT + "/Materials/Instances/MI_Black")
    glass = EAL.load_asset(ROOT + "/Materials/Instances/MI_Glass")
    screen = material_instance("MI_Story_PhoneScreen", "M_Glow", tint=(0.32, 0.42, 0.62), glow=1.2)
    led = material_instance("MI_Story_LED", "M_Glow", tint=(1.0, 0.05, 0.02), glow=8.0)
    leather = material_instance("MI_Story_Leather", "M_Flat", tint=(0.11, 0.035, 0.025), rough=0.55)
    f = "Story/Props"
    # Maya's phone, face up on the hall floor, screen still lit
    place(cube, (25, -150, 61.45), (0, 25, 0), (0.075, 0.155, 0.009), "Story_MayaPhone", f, mats=[black])
    place(cube, (25, -150, 61.95), (0, 25, 0), (0.066, 0.14, 0.001), "Story_MayaPhone_Screen", f, collide=False, mats=[screen])
    glow = place(unreal.PointLight, (25, -150, 66), label="Story_MayaPhone_Light", folder=f)
    c = glow.get_component_by_class(unreal.PointLightComponent)
    c.set_mobility(unreal.ComponentMobility.MOVABLE)
    c.set_intensity_units(unreal.LightUnits.CANDELAS)
    c.set_intensity(0.6)
    c.set_light_color(unreal.LinearColor(0.55, 0.7, 1.0, 1.0))
    c.set_attenuation_radius(90.0)
    c.set_cast_shadows(False)
    # Maya's diary on her desk; voice recorder on the bedroom nightstand
    place(cube, (790, 250, 137.6), (0, -12, 0), (0.15, 0.21, 0.03), "Story_Diary", f, mats=[leather])
    place(cube, (-268, -1165, 117.3), (0, 8, 0), (0.12, 0.065, 0.025), "Story_Recorder", f, mats=[black])
    place(cube, (-224, -1162, 118.7), (0, 8, 0), (0.008, 0.008, 0.004), "Story_Recorder_LED", f, collide=False, mats=[led])
    # Family photos thrown down and smashed
    portrait = EAL.load_asset(ROOT + "/Meshes/SM_Painting_Portrait/StaticMeshes/SM_Painting_Portrait") or \
        EAL.load_asset(ROOT + "/Meshes/SM_Painting_Portrait")
    rng = random.Random(7)
    for label, (x, y, yaw) in (("Story_FallenPortrait", (-185, -300, 20)), ("Story_FallenPortrait2", (330, 40, -35))):
        a = place(portrait, (x, y, 80), (0, yaw, 90), label=label, folder=f)
        o, e = a.get_actor_bounds(False)
        a.set_actor_location(unreal.Vector(x, y, 80 - (o.z - e.z) + 60.3), False, False)
        for i in range(7):
            ang, dist = rng.uniform(0, 2 * math.pi), rng.uniform(25, 70)
            place(cube, (x + dist * math.cos(ang), y + dist * math.sin(ang), 60.4), (0, rng.uniform(0, 180), 0),
                  (rng.uniform(0.02, 0.07), rng.uniform(0.01, 0.04), 0.002), "{}_Shard{}".format(label, i), f + "/Glass",
                  collide=False, mats=[glass])


PLANK_X = 1195.0       # the boarded stairwell's kitchen side (the stairs reach x 1201 since widen_house.py)
CELLAR_X = (PLANK_X + 1365.0) / 2.0
CELLAR_DOOR_SX = 1.3   # door frame 1.69 m outside, 1.33 m clear


def add_cellar_door(cube):
    """He boarded the stairwell in and fitted a door: from the kitchen the cellar is just another door."""
    f = "Story/CellarDoor"
    wood = EAL.load_asset(ROOT + "/Materials/Instances/MI_WoodOld")
    dark = EAL.load_asset(ROOT + "/Materials/Instances/MI_WoodDark")
    frame = EAL.load_asset(ROOT + "/Meshes/SM_DoorFrame_Interior/StaticMeshes/SM_DoorFrame_Interior")
    door = EAL.load_asset(ROOT + "/Meshes/SM_Door_Interior/StaticMeshes/SM_Door_Interior")
    # the stairwell is 1.7 m wide since widen_house.py (planks at x 1195, outer wall at 1365): a 1.3x door fills it
    sx = CELLAR_DOOR_SX
    place(frame, (CELLAR_X, -1000, 60), scale=(sx, 1, 1), label="DoorFrame_Cellar", folder=f)
    # hinged on the east side so it swings open flat against the outer wall, not across the pantry
    d = place(door, (CELLAR_X + 51.0 * sx, -1000, 60), (0, 180, 0), (sx, 1, 1), label="Door_Cellar", folder=f)
    d.static_mesh_component.set_mobility(unreal.ComponentMobility.MOVABLE)  # hinge is the pivot: E opens it
    put(d.static_mesh_component, can_ever_affect_navigation=False)
    place(cube, (CELLAR_X, -1000, 320.75), scale=((1365 - PLANK_X) / 100.0, 0.12, 0.785), label="Cellar_Lintel",
          folder=f, mats=[wood])
    rng = random.Random(3)
    # west side: vertical planks from the door back to the end of the stairwell
    y, n = -1013.0, 0
    while y > -1478.0:
        w = rng.uniform(13.0, 17.0)
        h = rng.uniform(296.0, 300.0)
        place(cube, (PLANK_X + rng.uniform(-0.8, 0.8), y - w / 2, 60 + h / 2), (0, 0, rng.uniform(-0.4, 0.4)),
              (0.05, (w - 0.4) / 100.0, h / 100.0), "Cellar_Plank_W{:02d}".format(n), f, mats=[wood if n % 5 else dark])
        y -= w
        n += 1
    # far end
    count = int((1365 - PLANK_X) / 15.6)
    for i in range(count):
        x = PLANK_X + i * 15.6 + 7.8
        place(cube, (x, -1480 + rng.uniform(-0.8, 0.8), 210), scale=(0.152, 0.05, 3.0), label="Cellar_Plank_N{}".format(i),
              folder=f, mats=[wood])
    # cross battens on the kitchen side, nailed on in a hurry
    for i, (z, tilt) in enumerate(((110, 1.5), (300, -1.0))):
        place(cube, (PLANK_X - 5, -1245, z), (tilt, 0, 0), (0.035, 4.7, 0.12), "Cellar_Batten_{}".format(i), f, mats=[dark])


# ------------------------------------------------------------------ chapters 4-5 and the ending
def plank_wall(cube, a, b, z0, z1, label, folder, mats, rng):
    """Vertical rough planks from point a to point b (x, y), floor z0 to ceiling z1."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = math.hypot(dx, dy)
    yaw = math.degrees(math.atan2(dy, dx))
    ux, uy = dx / length, dy / length
    s, n = 0.0, 0
    while s < length - 1.0:
        w = min(rng.uniform(13.0, 17.0), length - s)
        h = (z1 - z0) - rng.uniform(0.0, 4.0)
        c = s + w / 2.0
        place(cube, (a[0] + ux * c, a[1] + uy * c, z0 + h / 2.0), (0, yaw, rng.uniform(-0.4, 0.4)),
              ((w - 0.4) / 100.0, 0.05, h / 100.0), "{}_{:02d}".format(label, n), folder, mats=[mats[n % len(mats)]])
        s += w
        n += 1


def add_hidden_room(cube):
    """Chapter 4: in the cellar's far corner he boarded off a little room for what was left of Maya."""
    f = "Story/HiddenRoom"
    rng = random.Random(11)
    wood = EAL.load_asset(ROOT + "/Materials/Instances/MI_WoodOld")
    dark = EAL.load_asset(ROOT + "/Materials/Instances/MI_WoodDark")
    black = EAL.load_asset(ROOT + "/Materials/Instances/MI_Black")
    floor, top = -260.0, -6.0
    sx = CELLAR_DOOR_SX  # as wide as the cellar door
    half = 65.0 * sx     # the frame's outer half-width
    plank_wall(cube, (1090, -1600), (1200 - half, -1600), floor, top, "Hidden_PlankN_A", f, [wood, dark], rng)
    plank_wall(cube, (1200 + half, -1600), (1366, -1600), floor, top, "Hidden_PlankN_B", f, [wood, wood, dark], rng)
    plank_wall(cube, (1090, -1600), (1090, -1760), floor, top, "Hidden_PlankW", f, [wood, dark, wood], rng)
    place(cube, (1200, -1600, (floor + 221.5 + top) / 2.0), scale=(2 * half / 100.0, 0.1, (top - floor - 221.5) / 100.0),
          label="Hidden_Lintel", folder=f, mats=[wood])
    frame = EAL.load_asset(ROOT + "/Meshes/SM_DoorFrame_Interior/StaticMeshes/SM_DoorFrame_Interior")
    door = EAL.load_asset(ROOT + "/Meshes/SM_Door_Interior/StaticMeshes/SM_Door_Interior")
    place(frame, (1200, -1600, floor), scale=(sx, 1, 1), label="DoorFrame_Hidden", folder=f, mats=[dark])
    d = place(door, (1200 - 51.0 * sx, -1600, floor), scale=(sx, 1, 1), label="Door_Hidden", folder=f, mats=[wood, black])
    d.static_mesh_component.set_mobility(unreal.ComponentMobility.MOVABLE)
    put(d.static_mesh_component, can_ever_affect_navigation=False)
    # what's inside
    suitcase = material_instance("MI_Story_Suitcase", "M_Flat", tint=(0.16, 0.05, 0.04), rough=0.5)
    place(cube, (1235, -1705, floor + 11), (0, 8, 0), (0.72, 0.46, 0.22), "Story_Belongings", f, mats=[suitcase])
    place(cube, (1180, -1660, floor + 1), (0, -20, 0), (0.55, 0.35, 0.015), "Story_Belongings_Coat", f, collide=False,
          mats=[EAL.load_asset(ROOT + "/Materials/Instances/MI_FabricRed")])
    crate = EAL.load_asset(ROOT + "/Meshes/SM_Crate/StaticMeshes/SM_Crate")
    place(crate, (1325, -1705, floor), (0, 12, 0), label="Hidden_Crate", folder=f)
    led = material_instance("MI_Story_LED", "M_Glow", tint=(1.0, 0.05, 0.02), glow=8.0)
    place(cube, (1325, -1705, floor + 61.5), (0, -15, 0), (0.12, 0.065, 0.025), "Story_FinalRecorder", f, mats=[black])
    place(cube, (1330, -1677, floor + 62.9), (0, -15, 0), (0.008, 0.008, 0.004), "Story_FinalRecorder_LED", f,
          collide=False, mats=[led])
    lamp = place(unreal.PointLight, (1230, -1690, floor + 190), label="Story_HiddenRoom_Light", folder=f)
    c = lamp.get_component_by_class(unreal.PointLightComponent)
    c.set_mobility(unreal.ComponentMobility.MOVABLE)
    c.set_intensity_units(unreal.LightUnits.CANDELAS)
    c.set_intensity(2.5)
    c.set_light_color(unreal.LinearColor(0.75, 0.8, 1.0, 1.0))
    c.set_attenuation_radius(380.0)
    return d


def add_keys(cube):
    """The cellar key on the study desk upstairs (the bedroom key is sewn into Maya's teddy: story logic only)."""
    brass = EAL.load_asset(ROOT + "/Materials/Instances/MI_Brass")
    tag = material_instance("MI_Story_KeyTag", "M_Flat", tint=(0.62, 0.54, 0.4), rough=0.9)
    key = import_key() or cube
    scale = (1.4, 1.4, 1.4) if key != cube else (0.07, 0.025, 0.008)  # a big old key, easy to recognise
    place(key, (-1318, -250, 476.2), (0, 35, 0), scale, "Story_CellarKey", "Story/Props", mats=[brass, tag])
    glint = place(unreal.PointLight, (-1312, -250, 500), label="Story_CellarKey_Light", folder="Story/Props")
    c = glint.get_component_by_class(unreal.PointLightComponent)
    c.set_mobility(unreal.ComponentMobility.MOVABLE)
    c.set_intensity_units(unreal.LightUnits.CANDELAS)
    c.set_intensity(0.5)
    c.set_light_color(unreal.LinearColor(1.0, 0.8, 0.5, 1.0))
    c.set_attenuation_radius(70.0)
    c.set_cast_shadows(False)


def import_key():
    """SourceArt/Meshes/SM_Key.glb, made by SourceArt/LayoutTools/make_key.py."""
    path = os.path.join(os.path.dirname(AUDIO_SRC), "Meshes", "SM_Key.glb")
    if not os.path.exists(path):
        unreal.log_warning("[HorrorHouse] No SM_Key.glb: run SourceArt/LayoutTools/make_key.py")
        return None
    t = unreal.AssetImportTask()
    put(t, filename=path, destination_path=STORY + "/Meshes", automated=True, replace_existing=True, save=False)
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([t])
    mesh = next((o for o in t.get_objects() if isinstance(o, unreal.StaticMesh)), None)
    if mesh:
        body = mesh.get_editor_property("body_setup")
        if body:
            put(body, collision_trace_flag=unreal.CollisionTraceFlag.CTF_USE_COMPLEX_AS_SIMPLE)
    return mesh


def add_ghost_and_cameras():
    """The Last Goodbye: Maya in the upstairs window, and the two cameras the ending cuts to."""
    f = "Story/Ending"
    g = place(unreal.Character, (500, 255, 492), (0, 100, 0), label="Story_MayaGhost", folder=f)
    mesh = g.get_editor_property("mesh")
    mesh.set_skeletal_mesh_asset(EAL.load_asset("/Game/Characters/Mannequins/Meshes/SKM_Quinn_Simple"))
    mesh.set_relative_location_and_rotation(unreal.Vector(0, 0, -89), unreal.Rotator(yaw=-90), False, False)
    put(mesh, animation_mode=unreal.AnimationMode.ANIMATION_BLUEPRINT)
    mesh.set_anim_instance_class(EAL.load_blueprint_class(MANNY_ANIM))
    pale = material_instance("MI_Story_Ghost", "M_Glow", tint=(0.55, 0.62, 0.78), glow=0.9)
    for i in range(mesh.get_num_materials()):
        mesh.set_material(i, pale)
    possess = getattr(unreal, "AutoPossessAI", None)
    if possess:
        put(g, auto_possess_ai=possess.DISABLED)
    g.set_actor_enable_collision(False)
    light = place(unreal.PointLight, (525, 150, 560), label="Story_GhostLight", folder=f)
    c = light.get_component_by_class(unreal.PointLightComponent)
    c.set_mobility(unreal.ComponentMobility.MOVABLE)
    c.set_intensity_units(unreal.LightUnits.CANDELAS)
    c.set_intensity(14.0)
    c.set_light_color(unreal.LinearColor(0.65, 0.75, 1.0, 1.0))
    c.set_attenuation_radius(450.0)

    def camera(label, at, look, fov):
        rot = unreal.MathLibrary.find_look_at_rotation(unreal.Vector(*at), unreal.Vector(*look))
        cam = place(unreal.CameraActor, at, (rot.pitch, rot.yaw, 0), label=label, folder=f)
        put(cam.camera_component, field_of_view=float(fov), constrain_aspect_ratio=False)
        return cam

    camera("CAM_Ending_Window", (1250, 1450, 165), (525, 300, 570), 26)   # Lena turns around at the car
    camera("CAM_Ending_Car", (1770, 1580, 150), (0, 300, 300), 62)         # from the driver's seat


# ------------------------------------------------------------------ the husband
MANNY = "/Game/Characters/Mannequins/Meshes/SKM_Manny_Simple"
MANNY_ANIM = "/Game/Characters/Mannequins/Anims/Unarmed/ABP_Unarmed"
HUSBAND_START = (760, -1250, -160)  # cellar; he stays hidden there until house_play wakes him


def add_navigation():
    """Navmesh over the whole property (house, both floors, cellar, yard), so he can follow Lena anywhere."""
    v = place(unreal.NavMeshBoundsVolume, (0, 0, 200), label="NavMeshBounds_Property", folder="Story/AI")
    v.set_actor_scale3d(unreal.Vector(31.5, 27.0, 6.0))  # brush is 200 cm: 6300 x 5400 x 1200 cm, z -400..800
    world = sub(unreal.UnrealEditorSubsystem).get_editor_world()
    navsys = unreal.NavigationSystemV1.get_navigation_system(world)
    if navsys:
        navsys.on_navigation_bounds_updated(v)  # it registered the 2 m brush at spawn; tell it the real size


def nav_link(a, b, label):
    """Two-way link the AI can path across even where the navmesh has a gap (1 m door frames, the narrow cellar stairs)."""
    mid = ((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0, (a[2] + b[2]) / 2.0)
    proxy = place(unreal.NavLinkProxy, mid, label=label, folder="Story/AI/Links")
    link = unreal.NavigationLink()
    put(link, left=unreal.Vector(a[0] - mid[0], a[1] - mid[1], a[2] - mid[2]),
        right=unreal.Vector(b[0] - mid[0], b[1] - mid[1], b[2] - mid[2]),
        direction=unreal.NavLinkDirection.BOTH_WAYS)
    put(proxy, point_links=[link])
    return proxy


def add_nav_links():
    """The default navmesh agent is 35 cm wide-ish, so the house's 102 cm door frames erode to nothing.
    Bridge every interior doorway, and the cellar stairs, with a link."""
    n = 0
    for a in sub(unreal.EditorActorSubsystem).get_all_level_actors():
        if not isinstance(a, unreal.StaticMeshActor) or a.get_actor_label() == "DoorFrame_Cellar":
            continue
        m = a.static_mesh_component.get_editor_property("static_mesh")
        if not (m and m.get_name().startswith("SM_DoorFrame")):
            continue
        p, yaw = a.get_actor_location(), math.radians(a.get_actor_rotation().yaw)
        nx, ny = -math.sin(yaw) * 80.0, math.cos(yaw) * 80.0  # the frame's local Y: through the doorway
        nav_link((p.x + nx, p.y + ny, p.z + 5), (p.x - nx, p.y - ny, p.z + 5), "NavLink_Door_{:02d}".format(n))
        n += 1
    # the main staircase's first step is 57 cm, above the navmesh step limit: living-room floor -> second tread
    nav_link((-830, -750, 62), (-680, -750, 135), "NavLink_StairsFoot")
    # (the pantry and cellar stairs are too tight for the navmesh; house_play walks him down a fixed route there)
    return n


def add_husband():
    """A plain Character: mannequin mesh and walk/run animation, AI controller, matte black. house_play.py drives him."""
    a = place(unreal.Character, HUSBAND_START, (0, 90, 0), (1.08, 1.08, 1.08), "Husband", "Story/AI")
    a.set_editor_property("tags", [unreal.Name(TAG), unreal.Name("Husband")])
    mesh = a.get_editor_property("mesh")
    mesh.set_skeletal_mesh_asset(EAL.load_asset(MANNY))
    mesh.set_relative_location_and_rotation(unreal.Vector(0, 0, -89), unreal.Rotator(yaw=-90), False, False)
    put(mesh, animation_mode=unreal.AnimationMode.ANIMATION_BLUEPRINT)
    mesh.set_anim_instance_class(EAL.load_blueprint_class(MANNY_ANIM))
    skin = material_instance("MI_Story_Husband", "M_Flat", tint=(0.012, 0.011, 0.011), rough=0.7)
    for i in range(mesh.get_num_materials()):
        mesh.set_material(i, skin)
    put(a.get_editor_property("character_movement"), max_walk_speed=130.0, orient_rotation_to_movement=True,
        rotation_rate=unreal.Rotator(yaw=300), max_step_height=62.0)  # the staircase's first step is 57 cm
    put(a, use_controller_rotation_yaw=False, ai_controller_class=unreal.AIController)
    possess = getattr(unreal, "AutoPossessAI", None)
    if possess:
        put(a, auto_possess_ai=possess.PLACED_IN_WORLD_OR_SPAWNED)


# ------------------------------------------------------------------ audio
AUDIO = STORY + "/Audio"
AUDIO_SRC = os.path.join(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()), "SourceArt", "Audio")
LOOPS = ("A_Amb_HouseDrone", "A_Heartbeat", "A_Husband_Breath")
SPATIAL = ("A_Step_", "A_Door_", "A_House_Creak", "A_Lock_", "A_Light_", "A_Husband_Breath", "A_Phone_Buzz",
           "V_Maya_FinallyHere", "V_Maya_FinalRecording")  # heard from where they happen; the rest play "in your head"


def attenuation():
    path = AUDIO + "/ATT_House"
    att = EAL.load_asset(path) if EAL.does_asset_exist(path) else unreal.AssetToolsHelpers.get_asset_tools().create_asset(
        "ATT_House", AUDIO, unreal.SoundAttenuation, unreal.SoundAttenuationFactory())
    s = att.get_editor_property("attenuation")
    put(s, attenuate=True, spatialize=True, falloff_distance=2200.0,
        attenuation_shape_extents=unreal.Vector(150.0, 0.0, 0.0))
    put(att, attenuation=s)
    return att


def import_audio():
    """SourceArt/Audio/*.wav -> /Game/HorrorHouse/Story/Audio (made by SourceArt/AudioTools/make_audio.py)."""
    if not os.path.isdir(AUDIO_SRC):
        unreal.log_warning("[HorrorHouse] No SourceArt/Audio folder: run SourceArt/AudioTools/make_audio.py")
        return 0
    att = attenuation()
    tasks, names = [], []
    for f in sorted(os.listdir(AUDIO_SRC)):
        if f.lower().endswith(".wav"):
            t = unreal.AssetImportTask()
            put(t, filename=os.path.join(AUDIO_SRC, f), destination_path=AUDIO, automated=True, replace_existing=True, save=False)
            tasks.append(t)
            names.append(os.path.splitext(f)[0])
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks(tasks)
    n = 0
    for name in names:
        sw = EAL.load_asset("{}/{}".format(AUDIO, name))
        if not isinstance(sw, unreal.SoundWave):
            unreal.log_warning("[HorrorHouse] Sound did not import: " + name)
            continue
        put(sw, looping=name in LOOPS)
        if name.startswith(SPATIAL):
            put(sw, attenuation_settings=att)
        n += 1
    EAL.save_directory(AUDIO, only_if_is_dirty=True, recursive=True)
    log("Imported {} sounds".format(n))
    return n


# ------------------------------------------------------------------ entry point
def build_story():
    if sub(unreal.LevelEditorSubsystem).is_in_play_in_editor():
        unreal.log_error("[HorrorHouse] Stop Play first, then run build_story again.")
        return
    import_audio()
    world = open_story_map()
    removed = clear_generated(world)
    cube = EAL.load_asset(CUBE)
    add_cellar_door(cube)
    add_blood(blood_instance())
    add_mirror_writing()
    add_props(cube)
    add_hidden_room(cube)
    add_keys(cube)
    add_ghost_and_cameras()
    add_navigation()
    add_nav_links()
    add_husband()
    EAL.save_directory(STORY, only_if_is_dirty=True, recursive=True)
    if not sub(unreal.LevelEditorSubsystem).save_current_level():
        raise RuntimeError("Could not save " + MAP_STORY)
    _nav["ticks"], _nav["started"] = 0, False
    _nav["handle"] = unreal.register_slate_post_tick_callback(_build_nav)
    log("Story map ready ({} old pieces replaced). Building the husband's navmesh...".format(removed))


_nav = {}


def _build_nav(_dt):
    """Rebuild the navmesh a moment after the bounds changed (same-tick rebuilds miss the new bounds), then save."""
    _nav["ticks"] += 1
    world = sub(unreal.UnrealEditorSubsystem).get_editor_world()
    if not _nav["started"]:
        if _nav["ticks"] >= 30:
            unreal.SystemLibrary.execute_console_command(world, "RebuildNavigation")
            _nav["started"], _nav["ticks"] = True, 0
        return
    if _nav["ticks"] < 60 or unreal.NavigationSystemV1.is_navigation_being_built(world):
        return
    unreal.unregister_slate_post_tick_callback(_nav["handle"])
    if world.get_path_name().split(".")[0] == MAP_STORY:
        sub(unreal.LevelEditorSubsystem).save_current_level()
    log("Navmesh built. Open L_Story and press Play.")
