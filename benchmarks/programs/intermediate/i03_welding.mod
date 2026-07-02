! ============================================================
! RobotIR-generated RAPID
! Program  : I03 Welding Seam
! Author   : unknown
! Robot    : irb2600 (ABB IRB 2600)
! RobotIR  : v0.1
! Generated: 2026-07-02T06:12:07Z
! WARNING   : Do not edit manually — regenerate from source.
! ============================================================

MODULE I03_Welding_Seam

    ! --- RobotIR target declarations ---
    CONST jointtarget j1 := [[0.0000,-90.0002,90.0002,-90.0002,-90.0002,0.0000],[9E9,9E9,9E9,9E9,9E9,9E9]];

    PROC torch_on()
        SetDO do2, 1;
        WaitTime 0.5000;
    ENDPROC

    PROC torch_off()
        SetDO do2, 0;
        WaitTime 0.2000;
    ENDPROC

    PROC weld_seam(robtarget seam_start, robtarget seam_end, robtarget approach)
        torch_off;
        MoveAbsJ approach \NoEOffs, v400, z10, tool0;
        MoveL seam_start, v50, fine, tool0 \WObj:=wobj0;
        WaitTime 0.2000;
        torch_on;
        MoveL seam_end, v10, fine, tool0 \WObj:=wobj0;
        torch_off;
        MoveL approach, v50, z10, tool0 \WObj:=wobj0;
        MoveAbsJ j1 \NoEOffs, v400, fine, tool0;
    ENDPROC

    PROC main()
        ! Entry point — calls the primary skill
        weld_seam;
    ENDPROC

ENDMODULE
