import traceback, sys
sys.path.insert(0, r'C:\Users\shekh\New folder (5)\RobotIR\src')

import robotir.backend.ur.backend
from robotir.compiler import Compiler, CompilerOptions
from robotir.capability.profile import RobotProfile

profile = RobotProfile.from_yaml_file(
    r'C:\Users\shekh\New folder (5)\RobotIR\src\robotir\capability\profiles\ur5e.yaml'
)
opts = CompilerOptions(backend='urscript', profile=profile,
                       analyze=True, verify_safety=True,
                       stop_on_analysis_error=False, stop_on_safety_error=False)
result = Compiler().compile_file(
    r'C:\Users\shekh\New folder (5)\RobotIR\examples\pick_and_place.robotir.yaml', opts
)

try:
    from robotir.visualizer3d.renderer import RobotIRViewer
    viewer = RobotIRViewer(result.program, title="RobotIR Pick & Place", auto_start=True)
    viewer.run()
except Exception:
    traceback.print_exc()
