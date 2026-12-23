# Runs every time the project opens. Builds the house once, then only adds the "Horror House" menu.
import unreal

_state = {"handle": None, "ticks": 0}


def _start(_dt):
    _state["ticks"] += 1
    if _state["ticks"] < 90 or unreal.AssetRegistryHelpers.get_asset_registry().is_loading_assets():
        return
    unreal.unregister_slate_post_tick_callback(_state["handle"])
    import horror_house
    horror_house.add_menu()
    if not horror_house.is_built():
        horror_house.build()
    import house_play
    house_play.start()  # E / F controls while playing in the editor


_state["handle"] = unreal.register_slate_post_tick_callback(_start)
