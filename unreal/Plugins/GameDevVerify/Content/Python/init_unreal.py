"""Runs when the editor starts (Unreal runs every plugin's Content/Python/init_unreal.py): registers the
GameDevVerify toolset, so Unreal's MCP server offers game-dev-verify's checks to AI agents. Needs Unreal 5.9's
Toolset Registry; on older engines nothing happens and gv-unreal (headless) still works."""
import unreal

try:
    if hasattr(unreal, "ToolsetRegistry") and hasattr(unreal, "ToolsetDefinition"):
        from toolset_registry.registration import Registration
        from gv_unreal.toolset import GameDevVerifyToolset

        GV_REGISTRATION = Registration([GameDevVerifyToolset])
        if GV_REGISTRATION.register():
            unreal.log("GameDevVerify: registered the GameDevVerify toolset (run_check, list_checks, read_report)")
except Exception as e:  # noqa: BLE001 - never break the editor's start-up over this
    unreal.log_warning("GameDevVerify: the toolset wasn't registered: %s" % e)
