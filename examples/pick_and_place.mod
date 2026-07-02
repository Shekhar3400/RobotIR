! ============================================================
! RobotIR-generated RAPID
! Program  : Pick and Place
! Author   : RobotIR Team
! Robot    : irb2600 (ABB IRB 2600)
! RobotIR  : v0.1
! Generated: 2026-07-01T14:40:57Z
! WARNING   : Do not edit manually — regenerate from source.
! ============================================================

MODULE Pick_and_Place

    ! --- RobotIR target declarations ---
    CONST robtarget pre_pick := [[400.0000,-200.0000,350.0000],[0.000001,1.000000,0.000000,0.000000],[0,0,0,0],[9E9,9E9,9E9,9E9,9E9,9E9]];
    CONST robtarget pre_place := [[200.0000,400.0000,350.0000],[0.000001,1.000000,0.000000,0.000000],[0,0,0,0],[9E9,9E9,9E9,9E9,9E9,9E9]];
    CONST jointtarget j1 := [[0.0000,-90.0002,90.0002,-90.0002,-90.0002,0.0000],[9E9,9E9,9E9,9E9,9E9,9E9]];

    PROC open_gripper()
        SetDO do0, 0;
        WaitTime 0.3000;
    ENDPROC

    PROC close_gripper()
        SetDO do0, 1;
        WaitTime 0.3000;
        ! Verify grasp by checking gripper DI feedback
        IF get_digital_in(1) == False THEN
            ! Grasp failure — object not detected
            SetDO do1, 1;
        ENDIF
    ENDPROC

    PROC pick_and_place(robtarget pick_pose, robtarget place_pose, num approach_height, num travel_speed)
        ! === Pick Phase ===
        open_gripper;
        MoveAbsJ pre_pick \NoEOffs, v500, z20, tool0;
        MoveL pick_pose, v150, fine, tool0 \WObj:=wobj0;
        close_gripper;
        MoveL pre_pick, v150, z20, tool0 \WObj:=wobj0;
        ! === Transit Phase ===
        MoveAbsJ pre_place \NoEOffs, v600, z20, tool0;
        ! === Place Phase ===
        MoveL place_pose, v150, fine, tool0 \WObj:=wobj0;
        open_gripper;
        MoveL pre_place, v200, fine, tool0 \WObj:=wobj0;
        ! === Return to Home ===
        MoveAbsJ j1 \NoEOffs, v400, fine, tool0;
    ENDPROC

    PROC main()
        ! Entry point — calls the primary skill
        pick_and_place 0.1, 0.5;
    ENDPROC

ENDMODULE
