"""Sample guard for L_Play. The Behavior Tree's Move To task follows the Enemy blackboard key."""
import unreal


def setup(world, args):
    global guard, player, rules, struck
    rules, struck = args, False
    player = unreal.GameplayStatics.get_player_pawn(world, 0)
    if args.get("pen"):
        player.set_actor_location(unreal.Vector(-1000, 1000, 96), False, True)
    tree = unreal.load_asset("/Game/AI/BT_Guard")
    guard = unreal.AIHelperLibrary.spawn_ai_from_class(world, unreal.Character, tree, unreal.Vector(-700, 0, 100))
    guard.set_actor_label("Guard")
    if args.get("stop_tree"):
        guard.get_controller().brain_component.stop_logic("Guard disabled")
    if args.get("frozen"):
        guard.character_movement.max_walk_speed = 0


def tick(world, frame):
    global struck
    controller = guard.get_controller()
    if rules.get("switch_tree") and frame == 10:
        # A different asset with the same name, tasks and blackboard.
        controller.run_behavior_tree(unreal.load_asset("/Game/AI/Alternate/BT_Guard"))
    distance = guard.get_distance_to(player)
    if distance <= rules.get("sight_cm", 1500) and controller.line_of_sight_to(player):
        controller.blackboard.set_value_as_object("Enemy", player)
        if not struck and distance <= rules.get("attack_cm", 140):
            unreal.GameplayStatics.apply_damage(player, 15, controller, guard, unreal.DamageType)
            struck = True
