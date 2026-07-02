module @Pick_and_Place {

  "robotir.skill" {sym_name = "open_gripper", entry = false, parameters = []} (
    "robotir.setdo" {channel = 0, value = false}
    "robotir.wait" {kind = "WaitTime", duration = 0.3}
    "robotir.return"
  )
  "robotir.skill" {sym_name = "close_gripper", entry = false, parameters = []} (
    "robotir.setdo" {channel = 0, value = true}
    "robotir.wait" {kind = "WaitTime", duration = 0.3}
    "robotir.comment" {text = "Verify grasp by checking gripper DI feedback"}
    "robotir.if" {condition = "get_digital_in(1) == False"} (
      "robotir.comment" {text = "Grasp failure — object not detected"}
      "robotir.setdo" {channel = 1, value = true}
      "robotir.return"
    ) (
      "robotir.return"
    )    "robotir.return"
  )
  "robotir.skill" {sym_name = "pick_and_place", entry = true, parameters = [pick_pose, place_pose, approach_height, travel_speed]} (
    "robotir.comment" {text = "=== Pick Phase ==="}
    "robotir.call" {callee = "open_gripper", args = {}}
    %5 = "robotir.assign" {variable = "pre_pick", value = [0.4, -0.2, 0.35, 3.14159, 0.0, 0.0], type_hint = "Pose"} : !robotir.pose
    "robotir.movej" {speed = 0.5, acceleration = 0.5, blend_radius = 0.02, target_ref = "pre_pick"}
    "robotir.movel" {speed = 0.15, acceleration = 0.3, blend_radius = 0.0, target_ref = "pick_pose"}
    "robotir.call" {callee = "close_gripper", args = {}}
    "robotir.movel" {speed = 0.15, acceleration = 0.3, blend_radius = 0.02, target_ref = "pre_pick"}
    "robotir.comment" {text = "=== Transit Phase ==="}
    %6 = "robotir.assign" {variable = "pre_place", value = [0.2, 0.4, 0.35, 3.14159, 0.0, 0.0], type_hint = "Pose"} : !robotir.pose
    "robotir.movej" {speed = 0.6, acceleration = 0.5, blend_radius = 0.02, target_ref = "pre_place"}
    "robotir.comment" {text = "=== Place Phase ==="}
    "robotir.movel" {speed = 0.15, acceleration = 0.3, blend_radius = 0.0, target_ref = "place_pose"}
    "robotir.call" {callee = "open_gripper", args = {}}
    "robotir.movel" {speed = 0.2, acceleration = 0.3, blend_radius = 0.0, target_ref = "pre_place"}
    "robotir.comment" {text = "=== Return to Home ==="}
    "robotir.movej" {speed = 0.4, acceleration = 0.4, blend_radius = 0.0, target = [0.0, -1.5708, 1.5708, -1.5708, -1.5708, 0.0]}
    "robotir.return"
  )
}
