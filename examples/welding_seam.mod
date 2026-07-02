! ============================================================
! RobotIR-generated RAPID
! Program  : Welding Seam Skill
! Author   : RobotIR Team
! Robot    : irb2600 (ABB IRB 2600)
! RobotIR  : v0.1
! Generated: 2026-07-01T14:40:57Z
! WARNING   : Do not edit manually — regenerate from source.
! ============================================================

MODULE Welding_Seam_Skill

    ! --- RobotIR target declarations ---
    CONST jointtarget j1 := [[0.0000,-90.0002,90.0002,-90.0002,-90.0002,0.0000],[9E9,9E9,9E9,9E9,9E9,9E9]];

    PROC torch_on()
        ! Energise welding torch (digital output 2 = torch trigger)
        SetDO do2, 1;
        WaitTime 0.5000;
    ENDPROC

    PROC torch_off()
        SetDO do2, 0;
        WaitTime 0.2000;
    ENDPROC

    PROC weld_seam(robtarget seam_start, robtarget seam_end, num weld_speed, robtarget approach_pose)
        ! === Pre-weld Setup ===
        torch_off;
        MoveAbsJ approach_pose \NoEOffs, v400, z10, tool0;
        ! === Approach Seam Start ===
        MoveL seam_start, v50, fine, tool0 \WObj:=wobj0;
        WaitTime 0.2000;
        ! === Welding Pass ===
        torch_on;
        MoveL seam_end, v10, fine, tool0 \WObj:=wobj0;
        ! === Weld Complete ===
        torch_off;
        ! === Retract ===
        MoveL approach_pose, v50, z10, tool0 \WObj:=wobj0;
        MoveAbsJ j1 \NoEOffs, v400, fine, tool0;
        ! Weld seam skill complete.
    ENDPROC

    PROC main()
        ! Entry point — calls the primary skill
        weld_seam 0.008;
    ENDPROC

ENDMODULE
