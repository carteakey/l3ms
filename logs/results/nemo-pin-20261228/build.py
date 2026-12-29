"""Build one replacement libmtmd without modifying the serving tree."""
from pathlib import Path
import subprocess
import sys
import shlex

out=Path(sys.argv[1]).resolve()
out.mkdir()
root=Path('vendor/llama.cpp-chonk-v21').resolve()
build=root/'build'
source=root/'tools/mtmd/models/pixtral.cpp'
old='ggml_tensor * kernel = ggml_view_3d(ctx0, cur, n_merge, n_merge, cur->ne[2], 0, 0, 0);'
new='''// A zero-stride dummy view forces CUDA im2col back to the CPU.
        const size_t esz = ggml_element_size(cur);
        ggml_tensor * kernel = ggml_view_3d(ctx0, cur, n_merge, n_merge, cur->ne[2],
                                            n_merge * esz, n_merge * n_merge * esz, 0);'''
assert source.read_text().count(old)==1
patch=out/source.name
patch.write_text(source.read_text().replace(old,new))
unit=next(p for p in (build/'tools/mtmd/CMakeFiles/mtmd.dir/Unity').glob('*.cxx') if str(source) in p.read_text())
copy=out/unit.name
copy.write_text(unit.read_text().replace(str(source),str(patch)))
commands=subprocess.check_output(['ninja','-t','commands','mtmd'],cwd=build,text=True).splitlines()
obj=str(unit.relative_to(build))+'.o'
compile_cmd=next(c for c in commands if ' -o '+obj+' -c ' in c)
link=next(c for c in commands if ' -o bin/libmtmd.so.1.2.0 ' in c)
args=shlex.split(compile_cmd.split(' -MD ')[0])+['-I'+str(source.parent),'-o',str(out/'patch.o'),'-c',str(copy)]
subprocess.run(args,cwd=build,check=True)
args=shlex.split(link.removeprefix(': && ').removesuffix(' && :'))
assert obj in args
args[args.index(obj)]=str(out/'patch.o')
args[args.index('-o')+1]=str(out/'libmtmd.so.1')
subprocess.run([a for a in args if not a.startswith('-Wl,--dependency-file=')],cwd=build,check=True)
