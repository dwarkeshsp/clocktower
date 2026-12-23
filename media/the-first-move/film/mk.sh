# run on the GPU box
set -e
[ -d /work/oidn ] || (mkdir -p /work/oidn && curl -sSL https://github.com/RenderKit/oidn/releases/download/v2.3.3/oidn-2.3.3.x86_64.linux.tar.gz | tar xz -C /work/oidn --strip-components=1)
cd /work/film && nvcc -O3 -std=c++17 --extended-lambda -use_fast_math -w -I/work/oidn/include -L/work/oidn/lib -Xlinker -rpath -Xlinker /work/oidn/lib -o film film.cu -lOpenImageDenoise
