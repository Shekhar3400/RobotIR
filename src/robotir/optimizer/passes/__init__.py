from robotir.optimizer.passes.base import OptimizationPass
from robotir.optimizer.passes.dead_motion_elimination import DeadMotionEliminationPass
from robotir.optimizer.passes.motion_merge import MotionMergePass
from robotir.optimizer.passes.dead_skill_elimination import DeadSkillEliminationPass
from robotir.optimizer.passes.constant_fold import ConstantFoldingPass
from robotir.optimizer.passes.duplicate_wait_removal import DuplicateWaitRemovalPass
from robotir.optimizer.passes.comment_removal import CommentRemovalPass

__all__ = [
    "OptimizationPass",
    "DeadMotionEliminationPass",
    "MotionMergePass",
    "DeadSkillEliminationPass",
    "ConstantFoldingPass",
    "DuplicateWaitRemovalPass",
    "CommentRemovalPass",
]
