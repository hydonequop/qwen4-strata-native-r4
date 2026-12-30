@echo off
if not exist lab mkdir lab
cl /nologo /std:c++17 /O2 /arch:AVX2 /openmp /EHsc /LD swift.cpp /Folab\swift.obj /Felab\swift.dll /link /IMPLIB:lab\swift.lib
exit /b %errorlevel%
