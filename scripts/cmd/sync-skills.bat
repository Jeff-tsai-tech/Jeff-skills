@echo off
setlocal EnableExtensions DisableDelayedExpansion

for %%I in ("%~dp0..\..") do set "PROJECT_ROOT=%%~fI"
set "SOURCE_SKILLS=%PROJECT_ROOT%\skills"
set "CODEX_SKILLS=%USERPROFILE%\.codex\skills"
set "PRUNE=0"
set "WHAT_IF=0"

:parse_args
if "%~1"=="" goto args_done
if /I "%~1"=="-SourceSkills" goto set_source
if /I "%~1"=="--source-skills" goto set_source
if /I "%~1"=="-CodexSkills" goto set_destination
if /I "%~1"=="--codex-skills" goto set_destination
if /I "%~1"=="-Prune" goto enable_prune
if /I "%~1"=="--prune" goto enable_prune
if /I "%~1"=="-WhatIf" goto enable_what_if
if /I "%~1"=="--what-if" goto enable_what_if
if /I "%~1"=="-Help" goto show_help
if /I "%~1"=="--help" goto show_help
if /I "%~1"=="-h" goto show_help
if /I "%~1"=="/?" goto show_help
>&2 echo error: unknown option "%~1"
exit /b 2

:set_source
if "%~2"=="" goto source_argument_missing
set "SOURCE_SKILLS=%~2"
shift
shift
goto parse_args

:source_argument_missing
>&2 echo error: %~1 requires a path
exit /b 2

:set_destination
if "%~2"=="" goto destination_argument_missing
set "CODEX_SKILLS=%~2"
shift
shift
goto parse_args

:destination_argument_missing
>&2 echo error: %~1 requires a path
exit /b 2

:enable_prune
set "PRUNE=1"
shift
goto parse_args

:enable_what_if
set "WHAT_IF=1"
shift
goto parse_args

:show_help
echo Usage: sync-skills.bat [options]
echo.
echo Create Codex skill junctions from this repository's skills directory.
echo.
echo Options:
echo   -SourceSkills PATH  Override the project skills source directory
echo   -CodexSkills PATH   Set the destination directory
echo   -Prune              Remove stale, non-hidden skill junctions
echo   -WhatIf             Show planned changes without applying them
echo   -Help, --help, /?   Show this help
exit /b 0

:args_done
if not defined SOURCE_SKILLS goto source_not_defined
if not defined CODEX_SKILLS goto destination_not_defined
for %%I in ("%SOURCE_SKILLS%") do set "SOURCE_SKILLS=%%~fI"
for %%I in ("%CODEX_SKILLS%") do set "CODEX_SKILLS=%%~fI"
if not exist "%SOURCE_SKILLS%\." goto source_not_found

set "DESTINATION_EXISTS=0"
if exist "%CODEX_SKILLS%\." goto destination_ready
if exist "%CODEX_SKILLS%" goto destination_not_directory
if "%WHAT_IF%"=="1" goto scan_source
mkdir "%CODEX_SKILLS%" >nul 2>&1
if errorlevel 1 goto destination_create_failed

:destination_ready
set "DESTINATION_EXISTS=1"
goto scan_source

:source_not_defined
>&2 echo error: source skills path is not defined
exit /b 1

:destination_not_defined
>&2 echo error: Codex skills path is not defined
exit /b 1

:source_not_found
>&2 echo error: source skills directory does not exist: "%SOURCE_SKILLS%"
exit /b 1

:destination_not_directory
>&2 echo error: Codex skills path is not a directory: "%CODEX_SKILLS%"
exit /b 1

:destination_create_failed
>&2 echo error: cannot create destination directory: "%CODEX_SKILLS%"
exit /b 1

:scan_source
set /a CREATED=0 >nul
set /a KEPT=0 >nul
set /a SKIPPED=0 >nul
set /a ERRORS=0 >nul

for /f "delims=" %%N in ('dir /b /a:d "%SOURCE_SKILLS%\*" 2^>nul') do call :process_skill "%%N"

if not "%PRUNE%"=="1" goto summary
if not "%DESTINATION_EXISTS%"=="1" goto summary
for /f "delims=" %%N in ('dir /b /a:l "%CODEX_SKILLS%\*" 2^>nul') do call :prune_link "%%N"

:summary
echo Done. created=%CREATED% kept=%KEPT% skipped=%SKIPPED% errors=%ERRORS%
if %ERRORS% GTR 0 exit /b 1
exit /b 0

:process_skill
set "NAME=%~1"
if "%NAME:~0,1%"=="." goto skill_hidden
set "SOURCE=%SOURCE_SKILLS%\%NAME%"
if not exist "%SOURCE%\SKILL.md" goto skill_no_manifest
if exist "%SOURCE%\SKILL.md\." goto skill_no_manifest
set "DESTINATION=%CODEX_SKILLS%\%NAME%"
set "LINK_TARGET="
for /f "tokens=2 delims=[]" %%T in ('dir /a:l "%CODEX_SKILLS%\*" 2^>nul ^| findstr /L /C:" %NAME% [" ^| findstr /C:"<JUNCTION>" /C:"<SYMLINKD>"') do set "LINK_TARGET=%%T"
if defined LINK_TARGET goto skill_existing_link
if exist "%DESTINATION%\." goto skill_existing_path
if exist "%DESTINATION%" goto skill_existing_path
goto skill_create

:skill_hidden
set /a SKIPPED+=1 >nul
echo skip hidden: "%NAME%"
exit /b 0

:skill_no_manifest
set /a SKIPPED+=1 >nul
echo skip no SKILL.md: "%NAME%"
exit /b 0

:skill_existing_link
for %%I in ("%LINK_TARGET%") do set "LINK_TARGET=%%~fI"
if /I "%LINK_TARGET%"=="%SOURCE%" goto skill_keep
>&2 echo warning: skip existing junction with different target: "%DESTINATION%" points to "%LINK_TARGET%"
set /a ERRORS+=1 >nul
exit /b 0

:skill_existing_path
>&2 echo warning: skip existing non-junction path: "%DESTINATION%"
set /a ERRORS+=1 >nul
exit /b 0

:skill_keep
set /a KEPT+=1 >nul
echo keep: "%NAME%"
exit /b 0

:skill_create
if "%WHAT_IF%"=="1" goto skill_would_create
mklink /J "%DESTINATION%" "%SOURCE%" >nul
if errorlevel 1 goto skill_create_failed
set /a CREATED+=1 >nul
echo create: "%NAME%"
exit /b 0

:skill_would_create
set /a CREATED+=1 >nul
echo would create: "%DESTINATION%" from "%SOURCE%"
exit /b 0

:skill_create_failed
>&2 echo warning: failed to create junction: "%DESTINATION%" from "%SOURCE%"
set /a ERRORS+=1 >nul
exit /b 0

:prune_link
set "NAME=%~1"
if "%NAME:~0,1%"=="." exit /b 0
set "DESTINATION=%CODEX_SKILLS%\%NAME%"
dir /a:l "%CODEX_SKILLS%\*" 2>nul | findstr /L /C:" %NAME% [" | findstr /C:"<JUNCTION>" /C:"<SYMLINKD>" >nul
if errorlevel 1 exit /b 0
if not exist "%SOURCE_SKILLS%\%NAME%\SKILL.md" goto prune_stale
if exist "%SOURCE_SKILLS%\%NAME%\SKILL.md\." goto prune_stale
exit /b 0

:prune_stale
if "%WHAT_IF%"=="1" goto would_prune
rmdir "%DESTINATION%" >nul 2>&1
if errorlevel 1 goto prune_failed
echo prune: "%NAME%"
exit /b 0

:would_prune
echo would prune: "%NAME%"
exit /b 0

:prune_failed
>&2 echo warning: failed to prune junction: "%DESTINATION%"
set /a ERRORS+=1 >nul
exit /b 0
