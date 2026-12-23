"""Builds the Horror House levels from SourceArt/ (meshes, textures, manifest.json).

Output Log > Python console:
    import horror_house
    horror_house.build()                      build / rebuild both maps
    horror_house.view("CAM_03_LivingRoom")    look through a camera
    horror_house.render_views()               save a 1920x1080 picture of every view
"""
import json
import math
import os

import unreal

ROOT = "/Game/HorrorHouse"
MAP_FULL = ROOT + "/Maps/L_House"
MAP_CUT = ROOT + "/Maps/L_House_Cutaway"
SRC = os.path.join(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()), "SourceArt")

MEL = unreal.MaterialEditingLibrary
EAL = unreal.EditorAssetLibrary
MP = unreal.MaterialProperty


def sub(cls):
    return unreal.get_editor_subsystem(cls)


def log(msg):
    unreal.log("[HorrorHouse] " + msg)


def put(obj, **props):
    """Set properties one at a time; a property renamed by an engine update is reported, not fatal."""
    for name, value in props.items():
        try:
            obj.set_editor_property(name, value)
        except Exception as e:
            unreal.log_warning("[HorrorHouse] {}.{} not set: {}".format(type(obj).__name__, name, e))


def manifest():
    with open(os.path.join(SRC, "manifest.json"), encoding="utf-8") as f:
        return json.load(f)


def is_built():
    return EAL.does_asset_exist(MAP_FULL) and EAL.does_asset_exist(MAP_CUT)


# Plan coordinates (metres, X east, Y north, right-handed) -> Unreal (cm, left-handed)
def loc(p):
    return unreal.Vector(p[0] * 100.0, -p[1] * 100.0, p[2] * 100.0)


def look(src, dst):
    return unreal.MathLibrary.find_look_at_rotation(loc(src), loc(dst))


# ------------------------------------------------------------------ import
def import_file(path, folder):
    t = unreal.AssetImportTask()
    put(t, filename=path, destination_path=folder, automated=True, replace_existing=True, save=False)
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([t])
    return list(t.get_objects())


def import_textures(task):
    out = {}
    folder = os.path.join(SRC, "Textures")
    for f in sorted(os.listdir(folder)):
        name = os.path.splitext(f)[0]
        task.enter_progress_frame(1, "Importing texture " + name)
        path = "{0}/Textures/{1}".format(ROOT, name)
        tex = EAL.load_asset(path) if EAL.does_asset_exist(path) else None
        if tex is None:
            found = [o for o in import_file(os.path.join(folder, f), ROOT + "/Textures") if isinstance(o, unreal.Texture2D)]
            if not found:
                raise RuntimeError("Texture did not import: " + f)
            tex = found[0]
        if name.endswith("_N"):
            put(tex, srgb=False, compression_settings=unreal.TextureCompressionSettings.TC_NORMALMAP)
        out[name] = tex
    return out


# ------------------------------------------------------------------ materials
def new_material(name, kind, tex, textured):
    path = "{0}/Materials/{1}".format(ROOT, name)
    if EAL.does_asset_exist(path):
        return EAL.load_asset(path)
    m = unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, ROOT + "/Materials", unreal.Material, unreal.MaterialFactoryNew())

    def ex(cls, y, **props):
        e = MEL.create_material_expression(m, cls, -600, y)
        put(e, **props)
        return e

    tint = ex(unreal.MaterialExpressionVectorParameter, 0, parameter_name="Tint", default_value=unreal.LinearColor(1, 1, 1, 1))
    rough = ex(unreal.MaterialExpressionScalarParameter, 300, parameter_name="Roughness", default_value=0.8)
    metal = ex(unreal.MaterialExpressionScalarParameter, 400, parameter_name="Metallic", default_value=0.0)
    MEL.connect_material_property(rough, "", MP.MP_ROUGHNESS)
    MEL.connect_material_property(metal, "", MP.MP_METALLIC)
    colour = tint
    if textured:
        base = ex(unreal.MaterialExpressionTextureSampleParameter2D, -300, parameter_name="BaseTex", texture=tex["T_Leaves_BC" if kind == "foliage" else "T_Plaster_BC"])
        colour = MEL.create_material_expression(m, unreal.MaterialExpressionMultiply, -250, -150)
        MEL.connect_material_expressions(base, "RGB", colour, "A")
        MEL.connect_material_expressions(tint, "", colour, "B")
        if kind == "foliage":
            put(m, blend_mode=unreal.BlendMode.BLEND_MASKED, two_sided=True, opacity_mask_clip_value=0.4,
                shading_model=unreal.MaterialShadingModel.MSM_TWO_SIDED_FOLIAGE)
            MEL.connect_material_property(base, "A", MP.MP_OPACITY_MASK)
            MEL.connect_material_property(colour, "", MP.MP_SUBSURFACE_COLOR)
        else:
            nrm = ex(unreal.MaterialExpressionTextureSampleParameter2D, 550, parameter_name="NormalTex", texture=tex["T_Plaster_N"],
                     sampler_type=unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL)
            MEL.connect_material_property(nrm, "RGB", MP.MP_NORMAL)
            # curtains, shades and roof planes are single-sided sheets
            put(m, two_sided=True)
    MEL.connect_material_property(colour, "", MP.MP_BASE_COLOR)
    if kind == "emit":
        glow = ex(unreal.MaterialExpressionScalarParameter, 500, parameter_name="Glow", default_value=1.0)
        mul = MEL.create_material_expression(m, unreal.MaterialExpressionMultiply, -250, 500)
        MEL.connect_material_expressions(tint, "", mul, "A")
        MEL.connect_material_expressions(glow, "", mul, "B")
        MEL.connect_material_property(mul, "", MP.MP_EMISSIVE_COLOR)
        put(m, two_sided=True)
    if kind == "glass":
        put(m, blend_mode=unreal.BlendMode.BLEND_TRANSLUCENT, translucency_lighting_mode=unreal.TranslucencyLightingMode.TLM_SURFACE)
        op = ex(unreal.MaterialExpressionScalarParameter, 500, parameter_name="Opacity", default_value=0.18)
        MEL.connect_material_property(op, "", MP.MP_OPACITY)
    MEL.recompile_material(m)
    return m


def make_materials(spec, tex):
    masters = {
        ("opaque", True): new_material("M_Surface", "opaque", tex, True),
        ("opaque", False): new_material("M_Flat", "opaque", tex, False),
        ("foliage", True): new_material("M_Foliage", "foliage", tex, True),
        ("emit", False): new_material("M_Glow", "emit", tex, False),
        ("glass", False): new_material("M_GlassMaster", "glass", tex, False),
    }
    out = {}
    tools = unreal.AssetToolsHelpers.get_asset_tools()
    for name, p in spec.items():
        mi_name = "MI_" + name[2:]
        path = "{0}/Materials/Instances/{1}".format(ROOT, mi_name)
        mi = EAL.load_asset(path) if EAL.does_asset_exist(path) else tools.create_asset(
            mi_name, ROOT + "/Materials/Instances", unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
        MEL.set_material_instance_parent(mi, masters[(p["kind"], bool(p["tex"]))])
        c = p["col"]
        MEL.set_material_instance_vector_parameter_value(mi, "Tint", unreal.LinearColor(c[0], c[1], c[2], 1.0))
        MEL.set_material_instance_scalar_parameter_value(mi, "Roughness", p["rough"])
        MEL.set_material_instance_scalar_parameter_value(mi, "Metallic", p["metal"])
        if p["kind"] == "emit":
            MEL.set_material_instance_scalar_parameter_value(mi, "Glow", p["emit"])
        if p["tex"]:
            MEL.set_material_instance_texture_parameter_value(mi, "BaseTex", tex["T_{}_BC".format(p["tex"])])
            if p["kind"] != "foliage":
                # rugs/paintings without their own normal map keep the plaster default
                n = tex.get("T_{}_N".format(p["tex"]))
                if n:
                    MEL.set_material_instance_texture_parameter_value(mi, "NormalTex", n)
        MEL.update_material_instance(mi)
        out[name] = mi
    return out


# ------------------------------------------------------------------ meshes
def prepare_mesh(mesh, info, mats):
    sm_sub = sub(unreal.StaticMeshEditorSubsystem)
    # Nanite off: the windows contain glass, and these meshes are light enough without it
    nanite = mesh.get_editor_property("nanite_settings")
    if nanite.get_editor_property("enabled"):
        nanite.set_editor_property("enabled", False)
        sm_sub.set_nanite_settings(mesh, nanite, True)
    body = mesh.get_editor_property("body_setup")
    if body:
        put(body, collision_trace_flag=unreal.CollisionTraceFlag.CTF_USE_COMPLEX_AS_SIMPLE)
    slots = mesh.get_editor_property("static_materials")
    for i, s in enumerate(slots):
        names = [str(s.get_editor_property("material_slot_name")), str(s.get_editor_property("imported_material_slot_name"))]
        cur = s.get_editor_property("material_interface")
        if cur:
            names.append(cur.get_name())
        pick = next((n for n in names if n in mats), None)
        if pick is None:  # fall back on the exported slot order
            pick = next((k for k in mats for n in names if k == "MI_" + n or ("MI_" + k[2:]) == n), info["slots"][min(i, len(info["slots"]) - 1)])
        mesh.set_material(i, mats[pick])


def import_meshes(assets, mats, task):
    out = {}
    for name, info in assets.items():
        task.enter_progress_frame(1, "Importing mesh " + name)
        path = "{0}/Meshes/{1}".format(ROOT, name)
        mesh = None  # always re-import, so a new SourceArt replaces older models
        if mesh is None:
            found = [o for o in import_file(os.path.join(SRC, "Meshes", name + ".glb"), ROOT + "/Meshes") if isinstance(o, unreal.StaticMesh)]
            if not found:
                raise RuntimeError("Mesh did not import: " + name)
            mesh = found[0]
        prepare_mesh(mesh, info, mats)
        out[name] = mesh
    return out


def calibrate(mesh):
    """Measure how this engine version oriented/scaled glTF, so placement is right either way.
    The calibration box is 1 x 2 x 3 m: expected X 0..100, Y -200..0, Z 0..300."""
    b = mesh.get_bounding_box()
    lo, hi = b.min, b.max
    scale = 300.0 / max(hi.z - lo.z, 1e-6)
    pts = [(x * scale, y * scale) for x in (lo.x, hi.x) for y in (lo.y, hi.y)]
    for yaw in (0, 90, 180, 270):
        c, s = round(math.cos(math.radians(yaw))), round(math.sin(math.radians(yaw)))
        r = [(x * c - y * s, x * s + y * c) for x, y in pts]
        box = (min(p[0] for p in r), max(p[0] for p in r), min(p[1] for p in r), max(p[1] for p in r))
        if all(abs(a - e) < 2 for a, e in zip(box, (0, 100, -200, 0))):
            log("glTF calibration: scale {:.3f}, yaw {}".format(scale, yaw))
            return scale, yaw
    raise RuntimeError("Unexpected glTF orientation, bounds {} {}".format(lo, hi))


# ------------------------------------------------------------------ level
def spawn(what, p, rot=None, label="", folder=""):
    act = sub(unreal.EditorActorSubsystem)
    rot = rot or unreal.Rotator()
    a = act.spawn_actor_from_class(what, loc(p), rot) if isinstance(what, type) else act.spawn_actor_from_object(what, loc(p), rot)
    if a is None:
        raise RuntimeError("Could not place " + label)
    if label:
        a.set_actor_label(label)
    if folder:
        a.set_folder_path(folder)
    return a


def open_map(path):
    les = sub(unreal.LevelEditorSubsystem)
    if EAL.does_asset_exist(path):
        les.load_level(path)
        act = sub(unreal.EditorActorSubsystem)
        act.destroy_actors([a for a in act.get_all_level_actors() if not isinstance(a, unreal.WorldSettings)])
    elif not les.new_level(path):
        raise RuntimeError("Could not create " + path)


def add_atmosphere(cut):
    d = (0.457, 0.585, -0.669)  # moon from the front-left
    sun = spawn(unreal.DirectionalLight, (0, -14, 20), look((0, 0, 0), d), "Moon", "Lights/Sky")
    c = sun.get_component_by_class(unreal.DirectionalLightComponent)
    c.set_mobility(unreal.ComponentMobility.MOVABLE)
    c.set_intensity(5.0 if cut else 1.5)  # lux
    c.set_light_color(unreal.LinearColor(0.55, 0.68, 1.0, 1.0))
    put(c, atmosphere_sun_light=True, light_source_angle=2.0)
    spawn(unreal.SkyAtmosphere, (0, 0, 0), None, "SkyAtmosphere", "Lights/Sky")
    if not cut:
        spawn(unreal.VolumetricCloud, (0, 0, 0), None, "Clouds", "Lights/Sky")
    sky = spawn(unreal.SkyLight, (0, 0, 15), None, "SkyLight", "Lights/Sky")
    c = sky.get_component_by_class(unreal.SkyLightComponent)
    c.set_mobility(unreal.ComponentMobility.MOVABLE)
    put(c, real_time_capture=True, intensity=1.6)
    if not cut:
        fog = spawn(unreal.ExponentialHeightFog, (0, 0, 0), None, "Fog", "Lights/Sky")
        c = fog.get_component_by_class(unreal.ExponentialHeightFogComponent)
        put(c, fog_density=0.025, fog_height_falloff=0.35, enable_volumetric_fog=True)
    pp = spawn(unreal.PostProcessVolume, (0, 0, 2), None, "PostProcess", "Lights/Sky")
    s = pp.get_editor_property("settings")
    for k, v in dict(auto_exposure_min_brightness=-0.5, auto_exposure_max_brightness=0.5, vignette_intensity=0.2 if cut else 0.55,
                     bloom_intensity=0.6, film_grain_intensity=0.0 if cut else 0.2, motion_blur_amount=0.0).items():
        put(s, **{"override_" + k: True, k: v})
    put(pp, settings=s, unbound=True)


# ------------------------------------------------------------------ horror mood (full map only)
MOOD = dict(
    # dark but hazy and dull, never pitch black: lamps off you can still see the room, lamps on the room glows
    moon_lux=1.0, moon_color=(0.5, 0.58, 0.85), sky=1.2, sky_floor=(0.045, 0.05, 0.06),
    fog_density=0.05, fog_falloff=0.2, fog_color=(0.03, 0.033, 0.04), fog_scatter=0.4, fog_extinction=1.0,
    fog_glow=(0.005, 0.0054, 0.0064),        # volumetric haze that glows faintly even where no lamp reaches
    lamp_scale=0.85, lamp_reach=1.35, lamp_tint=(1.0, 0.85, 0.68), lamp_volumetric=2.0,
    exposure=(-1.8, 0.3, -0.75),             # min / max EV the eye adapts to, bias: lower min = it sees more in the dark
    ambient_leak=0.22,                       # Lumen skylight leaking: a floor of dim light in every room
    lifted_blacks=(0.014, 0.0145, 0.017),    # nothing on screen goes below this: hazy, not black
    contrast=0.95, saturation=0.62, bounce=1.5,
)


def apply_mood(m=None, save=False):
    """Dark, hazy, dull night that never goes pitch black; amber bulbs that light their room; graded, grainy picture.
    Runs on the open map's actors by label, so it can restyle L_House without a rebuild."""
    m = m or manifest()
    if save and current_map() != MAP_FULL:
        sub(unreal.LevelEditorSubsystem).load_level(MAP_FULL)
    actors = {a.get_actor_label(): a for a in sub(unreal.EditorActorSubsystem).get_all_level_actors()}
    k = MOOD
    moon = actors.get("Moon")
    if moon:
        c = moon.get_component_by_class(unreal.DirectionalLightComponent)
        c.set_intensity(k["moon_lux"])
        c.set_light_color(unreal.LinearColor(*k["moon_color"], 1.0))
        put(c, volumetric_scattering_intensity=1.5)
    sky = actors.get("SkyLight")
    if sky:
        put(sky.get_component_by_class(unreal.SkyLightComponent), intensity=k["sky"],
            lower_hemisphere_color=unreal.LinearColor(*k["sky_floor"], 1.0))
    fog = actors.get("Fog")
    if fog:
        c = fog.get_component_by_class(unreal.ExponentialHeightFogComponent)
        put(c, fog_density=k["fog_density"], fog_height_falloff=k["fog_falloff"],
            fog_inscattering_luminance=unreal.LinearColor(*k["fog_color"], 1.0),
            enable_volumetric_fog=True, volumetric_fog_scattering_distribution=k["fog_scatter"],
            volumetric_fog_albedo=unreal.Color(210, 212, 220, 255), volumetric_fog_extinction_scale=k["fog_extinction"],
            volumetric_fog_distance=4000.0)
        try:
            put(c, volumetric_fog_emissive=unreal.LinearColor(*k["fog_glow"], 1.0))
        except Exception as e:
            unreal.log_warning("[HorrorHouse] Fog glow not set: {}".format(e))
    pp = actors.get("PostProcess")
    if pp:
        s = pp.get_editor_property("settings")
        lo, hi, bias = k["exposure"]
        grade = dict(
            auto_exposure_min_brightness=lo, auto_exposure_max_brightness=hi, auto_exposure_bias=bias,
            color_saturation=unreal.Vector4(k["saturation"], k["saturation"] + 0.02, k["saturation"] + 0.08, 1.0),
            color_contrast=unreal.Vector4(k["contrast"], k["contrast"], k["contrast"], 1.0),
            color_gain_shadows=unreal.Vector4(0.96, 0.98, 1.02, 1.0),
            color_gain_highlights=unreal.Vector4(1.03, 0.99, 0.93, 1.0),
            color_offset_shadows=unreal.Vector4(*k["lifted_blacks"], 0.0),
            white_temp=6000.0,
            vignette_intensity=0.5, film_grain_intensity=0.3, scene_fringe_intensity=0.3,
            bloom_intensity=1.0, motion_blur_amount=0.0,
            indirect_lighting_intensity=k["bounce"],
            local_exposure_shadow_contrast_scale=0.55, local_exposure_highlight_contrast_scale=0.8,
            lumen_skylight_leaking=k["ambient_leak"],
            lumen_final_gather_quality=2.0, lumen_scene_lighting_quality=1.5,
        )
        for name, value in grade.items():
            try:
                put(s, **{"override_" + name: True, name: value})
            except Exception as e:  # a setting this engine version doesn't have
                unreal.log_warning("[HorrorHouse] Post-process {} not set: {}".format(name, e))
        put(pp, settings=s, unbound=True)
    tint = k["lamp_tint"]
    for l in m["lights"]:
        a = actors.get("Light_" + l["name"])
        if not a:
            continue
        c = a.get_component_by_class(unreal.PointLightComponent)
        c.set_intensity(l["cd"] * k["lamp_scale"])
        c.set_attenuation_radius(l["radius"] * 100.0 * k["lamp_reach"])
        col = l["color"]
        c.set_light_color(unreal.LinearColor(col[0] * tint[0], col[1] * tint[1], col[2] * tint[2], 1.0))
        put(c, volumetric_scattering_intensity=k["lamp_volumetric"])
    if save:
        sub(unreal.LevelEditorSubsystem).save_current_level()
    log("Horror mood applied")


def nav_friendly_doors(save=False):
    """Doors and gate leaves don't cut the navmesh, so AI paths go through closed doors. Same as the build does."""
    if save and current_map() != MAP_FULL:
        sub(unreal.LevelEditorSubsystem).load_level(MAP_FULL)
    n = 0
    for a in sub(unreal.EditorActorSubsystem).get_all_level_actors():
        if isinstance(a, unreal.StaticMeshActor):
            m = a.static_mesh_component.get_editor_property("static_mesh")
            if m and m.get_name().startswith(("SM_Door_", "SM_Gate_Leaf")):
                put(a.static_mesh_component, can_ever_affect_navigation=False)
                n += 1
    if save:
        sub(unreal.LevelEditorSubsystem).save_current_level()
    return n


def add_light(l):
    a = spawn(unreal.PointLight, l["loc"], None, "Light_" + l["name"], l["folder"])
    c = a.get_component_by_class(unreal.PointLightComponent)
    c.set_mobility(unreal.ComponentMobility.MOVABLE)
    c.set_intensity_units(unreal.LightUnits.CANDELAS)
    c.set_intensity(l["cd"])
    c.set_light_color(unreal.LinearColor(*l["color"], 1.0))
    c.set_attenuation_radius(l["radius"] * 100.0)
    c.set_source_radius(l["src"])
    c.set_cast_shadows(l["shadow"])


def build_map(path, m, meshes, cal, cut, task):
    open_map(path)
    scale, yaw0 = cal
    for p in m["places"]:
        task.enter_progress_frame(1, "Placing " + p["label"])
        if (cut and p["upper"]) or (not cut and p.get("cutonly")):
            continue
        info = m["assets"][p["mesh"]]
        a = spawn(meshes[p["mesh"]], p["loc"], unreal.Rotator(roll=0.0, pitch=0.0, yaw=yaw0 - p["rot"]), p["label"], p["folder"])
        k = scale * p["scale"]
        a.set_actor_scale3d(unreal.Vector(k * p.get("sx", 1.0), k, k))  # sx: wider door frames and doors (widen_house.py)
        c = a.static_mesh_component
        if not info["collision"]:
            c.set_collision_profile_name("NoCollision")
        if not info["shadow"]:
            c.set_cast_shadow(False)
        if p["mesh"].startswith("SM_Door_") or p["mesh"].startswith("SM_Gate_Leaf"):
            c.set_mobility(unreal.ComponentMobility.MOVABLE)  # hinge is the pivot: rotate yaw to open/close
            put(c, can_ever_affect_navigation=False)  # the navmesh runs through doorways; the husband opens doors as he goes
    for l in m["lights"]:
        if not (cut and l["upper"]):
            add_light(l)
    add_atmosphere(cut)
    cams = []
    for c in m["cameras"]:
        if c["cutaway"] != cut:
            continue
        a = spawn(unreal.CameraActor, c["loc"], look(c["loc"], c["look"]), c["name"], "Cameras")
        put(a.camera_component, field_of_view=float(c["fov"]), constrain_aspect_ratio=True, aspect_ratio=16.0 / 9.0)
        cams.append(a)
    if not cut:
        spawn(unreal.PlayerStart, (0, -22.0, 1.1), look((0, 0, 0), (0, 1, 0)), "PlayerStart")
        for gm in ("/Game/FirstPerson/Blueprints/BP_FirstPersonGameMode",):
            if EAL.does_asset_exist(gm):
                world = sub(unreal.UnrealEditorSubsystem).get_editor_world()
                put(world.get_world_settings(), default_game_mode=EAL.load_blueprint_class(gm))
                log("Using the First Person game mode")
        try:
            make_tour(cams)
        except Exception as e:
            unreal.log_warning("[HorrorHouse] Camera tour skipped: {}".format(e))
        apply_mood(m)
    if not sub(unreal.LevelEditorSubsystem).save_current_level():
        raise RuntimeError("Could not save " + path)


def make_tour(cams, seconds=4, fps=30):
    path = ROOT + "/Cinematics/LS_HouseTour"
    if EAL.does_asset_exist(path):
        EAL.delete_asset(path)
    seq = unreal.AssetToolsHelpers.get_asset_tools().create_asset("LS_HouseTour", ROOT + "/Cinematics", unreal.LevelSequence, unreal.LevelSequenceFactoryNew())
    seq.set_display_rate(unreal.FrameRate(fps, 1))
    n = seconds * fps
    seq.set_playback_start(0)
    seq.set_playback_end(n * len(cams))
    cuts = seq.add_track(unreal.MovieSceneCameraCutTrack)
    for i, cam in enumerate(cams):
        binding = seq.add_possessable(cam)
        s = cuts.add_section()
        s.set_range(i * n, (i + 1) * n)
        s.set_camera_binding_id(seq.get_binding_id(binding))


def build():
    m = manifest()
    ntex = len(os.listdir(os.path.join(SRC, "Textures")))
    total = ntex + len(m["assets"]) + 2 * len(m["places"]) + 4
    with unreal.ScopedSlowTask(total, "Building the Horror House...") as task:
        task.make_dialog(False)
        tex = import_textures(task)
        task.enter_progress_frame(2, "Creating materials")
        mats = make_materials(m["materials"], tex)
        meshes = import_meshes(m["assets"], mats, task)
        cal = calibrate(meshes["SM_Calibration"])
        EAL.save_directory(ROOT, only_if_is_dirty=True, recursive=True)
        build_map(MAP_CUT, m, meshes, cal, True, task)
        build_map(MAP_FULL, m, meshes, cal, False, task)
        task.enter_progress_frame(2, "Saving")
        EAL.save_directory(ROOT, only_if_is_dirty=True, recursive=True)
    try:  # stairs/player fit, flashlight, E/F controls
        import house_play
        house_play.setup()
    except Exception as e:
        unreal.log_warning("[HorrorHouse] house_play setup skipped: {}".format(e))
    try:  # L_Story keeps the story dressing; it only references L_House, so it survives this rebuild
        import story_house
        if not EAL.does_asset_exist(story_house.MAP_STORY):
            story_house.build_story()
    except Exception as e:
        unreal.log_warning("[HorrorHouse] story map skipped: {}".format(e))
    view("CAM_02_FrontView")
    log("DONE - use the 'Horror House' menu at the top of the editor for every view.")


# ------------------------------------------------------------------ views
def current_map():
    return sub(unreal.UnrealEditorSubsystem).get_editor_world().get_path_name().split(".")[0]


def find_camera(name):
    for a in sub(unreal.EditorActorSubsystem).get_all_level_actors():
        if isinstance(a, unreal.CameraActor) and a.get_actor_label() == name:
            return a
    return None


def view(name):
    """Open the right map and put the viewport at a camera."""
    cam = next(c for c in manifest()["cameras"] if c["name"] == name)
    path = MAP_CUT if cam["cutaway"] else MAP_FULL
    if current_map() != path:
        sub(unreal.LevelEditorSubsystem).load_level(path)
    a = find_camera(name)
    sub(unreal.UnrealEditorSubsystem).set_level_viewport_camera_info(a.get_actor_location(), a.get_actor_rotation())
    sub(unreal.LevelEditorSubsystem).editor_set_game_view(True)


_shots = {}


def render_views(width=1920, height=1080, settle=150):
    """Save every view to Saved/Screenshots. Keep the editor window open while it runs."""
    cams = sorted(manifest()["cameras"], key=lambda c: c["cutaway"])
    _shots.update(queue=[c["name"] for c in cams], wait=0, cam=None, task=None, size=(width, height), settle=settle)
    _shots["handle"] = unreal.register_slate_post_tick_callback(_shot_tick)


def _shot_tick(_dt):
    s = _shots
    try:
        if s["task"] is not None:
            if not s["task"].is_task_done():
                return
            s["task"] = s["cam"] = None
        if s["cam"] is None:
            if not s["queue"]:
                unreal.unregister_slate_post_tick_callback(s["handle"])
                log("All views saved in Saved/Screenshots")
                return
            s["cam"] = s["queue"].pop(0)
            s["wait"] = s["settle"]
            view(s["cam"])
            return
        s["wait"] -= 1  # let Lumen and the sky settle
        if s["wait"] <= 0:
            s["task"] = unreal.AutomationLibrary.take_high_res_screenshot(s["size"][0], s["size"][1], s["cam"] + ".png", find_camera(s["cam"]))
    except Exception:
        unreal.unregister_slate_post_tick_callback(s["handle"])
        raise


def build_story():
    import story_house
    story_house.build_story()


def add_menu():
    menus = unreal.ToolMenus.get()
    main = menus.find_menu("LevelEditor.MainMenu")
    if not main:
        return
    menu = main.add_sub_menu("HorrorHouse", "", "HorrorHouse", "Horror House")

    def entry(section, name, label, code):
        e = unreal.ToolMenuEntry(name=name, type=unreal.MultiBlockType.MENU_ENTRY)
        e.set_label(label)
        e.set_string_command(unreal.ToolMenuStringCommandType.PYTHON, "", "import horror_house; horror_house." + code)
        menu.add_menu_entry(section, e)

    for sec, label in (("Views", "Views"), ("Tools", "Tools")):
        menu.add_section(sec, label)
    for c in manifest()["cameras"]:
        parts = c["name"].split("_")
        entry("Views", c["name"], parts[1] + "  " + " ".join(parts[2:]), 'view("{}")'.format(c["name"]))
    entry("Tools", "Render", "Save a picture of every view", "render_views()")
    entry("Tools", "Mood", "Re-apply horror mood to L_House", "apply_mood(save=True)")
    entry("Tools", "Story", "Rebuild story dressing in L_Story", "build_story()")
    entry("Tools", "Rebuild", "Rebuild house + both maps (discards level edits)", "build()")
    menus.refresh_all_widgets()
