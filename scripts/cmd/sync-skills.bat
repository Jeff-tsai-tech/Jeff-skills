@echo off
setlocal EnableExtensions DisableDelayedExpansion

for %%I in ("%~dp0..\..") do set "PROJECT_ROOT=%%~fI"
set "SOURCE_SKILLS=%PROJECT_ROOT%\skills"
set "CODEX_SKILLS=%USERPROFILE%\.codex\skills"
set "CLAUDE_SKILLS=%USERPROFILE%\.claude\skills"
set "ANTIGRAVITY_MANIFEST=%USERPROFILE%\.gemini\config\skills.json"
set "PRUNE=0"
set "WHAT_IF=0"

:parse_args
if "%~1"=="" goto args_done
if /I "%~1"=="-SourceSkills" goto set_source
if /I "%~1"=="--source-skills" goto set_source
if /I "%~1"=="-CodexSkills" goto set_codex_destination
if /I "%~1"=="--codex-skills" goto set_codex_destination
if /I "%~1"=="-ClaudeSkills" goto set_claude_destination
if /I "%~1"=="--claude-skills" goto set_claude_destination
if /I "%~1"=="-AntigravityManifest" goto set_antigravity_manifest
if /I "%~1"=="--antigravity-manifest" goto set_antigravity_manifest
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
if "%~2"=="" goto argument_missing
set "SOURCE_SKILLS=%~2"
shift
shift
goto parse_args

:set_codex_destination
if "%~2"=="" goto argument_missing
set "CODEX_SKILLS=%~2"
shift
shift
goto parse_args

:set_claude_destination
if "%~2"=="" goto argument_missing
set "CLAUDE_SKILLS=%~2"
shift
shift
goto parse_args

:set_antigravity_manifest
if "%~2"=="" goto argument_missing
set "ANTIGRAVITY_MANIFEST=%~2"
shift
shift
goto parse_args

:argument_missing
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
echo Create Codex and Claude Code skill junctions and maintain the Antigravity skills manifest from this repository's skills directory.
echo.
echo Options:
echo   -SourceSkills PATH         Override the project skills source directory
echo   -CodexSkills PATH          Set the Codex destination directory
echo   -ClaudeSkills PATH         Set the Claude Code destination directory
echo   -AntigravityManifest PATH  Set the Antigravity skills.json manifest path
echo   -Prune                     Remove stale junctions managed by this source directory
echo   -WhatIf                    Show planned changes without applying them
echo   -Help, --help, /?          Show this help
exit /b 0

:args_done
if not defined SOURCE_SKILLS goto source_not_defined
if not defined CODEX_SKILLS goto codex_destination_not_defined
if not defined CLAUDE_SKILLS goto claude_destination_not_defined
if not defined ANTIGRAVITY_MANIFEST goto antigravity_manifest_not_defined
for %%I in ("%SOURCE_SKILLS%") do set "SOURCE_SKILLS=%%~fI"
for %%I in ("%CODEX_SKILLS%") do set "CODEX_SKILLS=%%~fI"
for %%I in ("%CLAUDE_SKILLS%") do set "CLAUDE_SKILLS=%%~fI"
for %%I in ("%ANTIGRAVITY_MANIFEST%") do set "ANTIGRAVITY_MANIFEST=%%~fI"
if not exist "%SOURCE_SKILLS%\." goto source_not_found

set "ANTIGRAVITY_SOURCE_JSON=%SOURCE_SKILLS:\=/%"
set "ANTIGRAVITY_NEEDS_CREATE=0"

set /a CREATED=0 >nul
set /a KEPT=0 >nul
set /a PRUNED=0 >nul
set /a SKIPPED=0 >nul
set /a ERRORS=0 >nul
set /a PLANNED_CREATED=0 >nul
set /a PLANNED_PRUNED=0 >nul

call :inspect_root "Codex" "%CODEX_SKILLS%" CODEX_EXISTS CODEX_LINKED
call :inspect_root "Claude Code" "%CLAUDE_SKILLS%" CLAUDE_EXISTS CLAUDE_LINKED
if /I "%CODEX_SKILLS%"=="%CLAUDE_SKILLS%" call :same_destination_error "Codex" "Claude Code"
call :inspect_antigravity_manifest

for /f "delims=" %%N in ('dir /b /a:d "%SOURCE_SKILLS%\*" 2^>nul') do call :preflight_skill "%%N"

if not "%PRUNE%"=="1" goto preflight_complete
if "%CODEX_EXISTS%"=="1" if not "%CODEX_LINKED%"=="1" for /f "delims=" %%N in ('dir /b /a:l "%CODEX_SKILLS%\*" 2^>nul') do call :preflight_prune "Codex" "%CODEX_SKILLS%" "%%N"
if "%CLAUDE_EXISTS%"=="1" if not "%CLAUDE_LINKED%"=="1" for /f "delims=" %%N in ('dir /b /a:l "%CLAUDE_SKILLS%\*" 2^>nul') do call :preflight_prune "Claude Code" "%CLAUDE_SKILLS%" "%%N"

:preflight_complete
if %ERRORS% GTR 0 goto preflight_failed
if "%WHAT_IF%"=="1" goto what_if_complete

call :ensure_root "Codex" "%CODEX_SKILLS%" CODEX_READY "%CODEX_LINKED%"
call :ensure_root "Claude Code" "%CLAUDE_SKILLS%" CLAUDE_READY "%CLAUDE_LINKED%"
call :apply_antigravity_manifest

for /f "delims=" %%N in ('dir /b /a:d "%SOURCE_SKILLS%\*" 2^>nul') do call :apply_skill "%%N"

if not "%PRUNE%"=="1" goto summary
if "%CODEX_READY%"=="1" for /f "delims=" %%N in ('dir /b /a:l "%CODEX_SKILLS%\*" 2^>nul') do call :apply_prune "Codex" "%CODEX_SKILLS%" "%%N"
if "%CLAUDE_READY%"=="1" for /f "delims=" %%N in ('dir /b /a:l "%CLAUDE_SKILLS%\*" 2^>nul') do call :apply_prune "Claude Code" "%CLAUDE_SKILLS%" "%%N"
goto summary

:what_if_complete
set "CREATED=%PLANNED_CREATED%"
set "PRUNED=%PLANNED_PRUNED%"
goto summary

:preflight_failed
set "CREATED=0"
set "PRUNED=0"

:summary
echo Done. created=%CREATED% kept=%KEPT% pruned=%PRUNED% skipped=%SKIPPED% errors=%ERRORS%
if %ERRORS% GTR 0 exit /b 1
exit /b 0

:source_not_defined
>&2 echo error: source skills path is not defined
exit /b 1

:codex_destination_not_defined
>&2 echo error: Codex skills path is not defined
exit /b 1

:claude_destination_not_defined
>&2 echo error: Claude Code skills path is not defined
exit /b 1

:antigravity_manifest_not_defined
>&2 echo error: Antigravity skills manifest path is not defined
exit /b 1

:source_not_found
>&2 echo error: source skills directory does not exist: "%SOURCE_SKILLS%"
exit /b 1

:same_destination_error
>&2 echo warning: %~1 and %~2 destinations must be different directories
set /a ERRORS+=1 >nul
exit /b 0

:inspect_root
set "ROOT_LABEL=%~1"
set "ROOT_PATH=%~2"
set "%~3=0"
set "%~4=0"
if exist "%ROOT_PATH%\." goto inspect_root_ready
if exist "%ROOT_PATH%" goto inspect_root_not_directory
exit /b 0

:inspect_root_ready
set "%~3=1"
if /I "%ROOT_PATH%"=="%SOURCE_SKILLS%" goto inspect_root_linked
for %%P in ("%ROOT_PATH%\..") do set "ROOT_PARENT=%%~fP"
set "ROOT_NAME="
for %%P in ("%ROOT_PATH%") do set "ROOT_NAME=%%~nxP"
if not defined ROOT_NAME exit /b 0
call :read_managed_link_target "%ROOT_PARENT%" "%ROOT_NAME%"
if not defined LINK_TARGET exit /b 0
if /I "%LINK_TARGET%"=="%SOURCE_SKILLS%" goto inspect_root_linked
exit /b 0

:inspect_root_linked
set "%~4=1"
set /a KEPT+=1 >nul
echo [%ROOT_LABEL%] keep: skills root "%ROOT_PATH%" already resolves to "%SOURCE_SKILLS%"
exit /b 0

:inspect_root_not_directory
>&2 echo warning: [%ROOT_LABEL%] skills path is not a directory: "%ROOT_PATH%"
set /a ERRORS+=1 >nul
exit /b 0

:inspect_antigravity_manifest
set "ANTIGRAVITY_ATTR="
for %%A in ("%ANTIGRAVITY_MANIFEST%") do set "ANTIGRAVITY_ATTR=%%~aA"
if defined ANTIGRAVITY_ATTR if /I "%ANTIGRAVITY_ATTR:~0,1%"=="d" goto inspect_antigravity_is_directory
if not exist "%ANTIGRAVITY_MANIFEST%" goto inspect_antigravity_missing
set "MANIFEST_LINE_COUNT="
for /f %%C in ('find /c /v "" ^< "%ANTIGRAVITY_MANIFEST%" 2^>nul') do set "MANIFEST_LINE_COUNT=%%C"
if not "%MANIFEST_LINE_COUNT%"=="7" goto inspect_antigravity_conflict
set "EXPECTED_LINE_1={"
set "EXPECTED_LINE_2=  _Q_entries_Q_: ["
set "EXPECTED_LINE_3=    {"
set "EXPECTED_LINE_4=      _Q_path_Q_: _Q_%ANTIGRAVITY_SOURCE_JSON%_Q_"
set "EXPECTED_LINE_5=    }"
set "EXPECTED_LINE_6=  ]"
set "EXPECTED_LINE_7=}"
set /a MANIFEST_LINE_INDEX=0 >nul
set "MANIFEST_MATCH=1"
for /f "usebackq delims=" %%L in ("%ANTIGRAVITY_MANIFEST%") do call :compare_manifest_line "%%L"
if not "%MANIFEST_LINE_INDEX%"=="7" set "MANIFEST_MATCH=0"
if not "%MANIFEST_MATCH%"=="1" goto inspect_antigravity_conflict
set /a KEPT+=1 >nul
echo [Antigravity] keep: skills manifest "%ANTIGRAVITY_MANIFEST%" already points to "%SOURCE_SKILLS%"
exit /b 0

:compare_manifest_line
set /a MANIFEST_LINE_INDEX+=1 >nul
if not "%MANIFEST_MATCH%"=="1" exit /b 0
set "ACTUAL_LINE=%~1"
setlocal EnableDelayedExpansion
set "ACTUAL_KEY=!ACTUAL_LINE:"=_Q_!"
set "EXPECTED_KEY="
if "!MANIFEST_LINE_INDEX!"=="1" set "EXPECTED_KEY=!EXPECTED_LINE_1!"
if "!MANIFEST_LINE_INDEX!"=="2" set "EXPECTED_KEY=!EXPECTED_LINE_2!"
if "!MANIFEST_LINE_INDEX!"=="3" set "EXPECTED_KEY=!EXPECTED_LINE_3!"
if "!MANIFEST_LINE_INDEX!"=="4" set "EXPECTED_KEY=!EXPECTED_LINE_4!"
if "!MANIFEST_LINE_INDEX!"=="5" set "EXPECTED_KEY=!EXPECTED_LINE_5!"
if "!MANIFEST_LINE_INDEX!"=="6" set "EXPECTED_KEY=!EXPECTED_LINE_6!"
if "!MANIFEST_LINE_INDEX!"=="7" set "EXPECTED_KEY=!EXPECTED_LINE_7!"
if not defined EXPECTED_KEY (
    endlocal
    set "MANIFEST_MATCH=0"
    exit /b 0
)
if not "!ACTUAL_KEY!"=="!EXPECTED_KEY!" (
    endlocal
    set "MANIFEST_MATCH=0"
    exit /b 0
)
endlocal
exit /b 0

:inspect_antigravity_is_directory
>&2 echo warning: [Antigravity] manifest path is a directory: "%ANTIGRAVITY_MANIFEST%"
set /a ERRORS+=1 >nul
exit /b 0

:inspect_antigravity_conflict
>&2 echo warning: [Antigravity] existing manifest has different content: "%ANTIGRAVITY_MANIFEST%"
set /a ERRORS+=1 >nul
exit /b 0

:inspect_antigravity_missing
if "%WHAT_IF%"=="1" goto inspect_antigravity_would_create
set "ANTIGRAVITY_NEEDS_CREATE=1"
exit /b 0

:inspect_antigravity_would_create
set /a PLANNED_CREATED+=1 >nul
echo [Antigravity] would create: "%ANTIGRAVITY_MANIFEST%" pointing to "%SOURCE_SKILLS%"
exit /b 0

:apply_antigravity_manifest
if not "%ANTIGRAVITY_NEEDS_CREATE%"=="1" exit /b 0
for %%P in ("%ANTIGRAVITY_MANIFEST%") do set "ANTIGRAVITY_PARENT=%%~dpP"
if "%ANTIGRAVITY_PARENT:~-1%"=="\" set "ANTIGRAVITY_PARENT=%ANTIGRAVITY_PARENT:~0,-1%"
if not exist "%ANTIGRAVITY_PARENT%\." (
    mkdir "%ANTIGRAVITY_PARENT%" >nul 2>&1
    if errorlevel 1 goto apply_antigravity_failed
)
>"%ANTIGRAVITY_MANIFEST%" echo {
>>"%ANTIGRAVITY_MANIFEST%" echo   "entries": [
>>"%ANTIGRAVITY_MANIFEST%" echo     {
>>"%ANTIGRAVITY_MANIFEST%" echo       "path": "%ANTIGRAVITY_SOURCE_JSON%"
>>"%ANTIGRAVITY_MANIFEST%" echo     }
>>"%ANTIGRAVITY_MANIFEST%" echo   ]
>>"%ANTIGRAVITY_MANIFEST%" echo }
if errorlevel 1 goto apply_antigravity_failed
set /a CREATED+=1 >nul
echo [Antigravity] create: skills manifest "%ANTIGRAVITY_MANIFEST%"
exit /b 0

:apply_antigravity_failed
>&2 echo warning: [Antigravity] failed to write skills manifest: "%ANTIGRAVITY_MANIFEST%"
set /a ERRORS+=1 >nul
exit /b 0

:preflight_skill
set "NAME=%~1"
if "%NAME:~0,1%"=="." goto preflight_skill_hidden
set "SOURCE=%SOURCE_SKILLS%\%NAME%"
call :test_manifest "%SOURCE%"
if not "%MANIFEST_OK%"=="1" goto preflight_skill_no_manifest
if not "%CODEX_LINKED%"=="1" call :preflight_destination "Codex" "%CODEX_SKILLS%" "%CODEX_EXISTS%"
if not "%CLAUDE_LINKED%"=="1" call :preflight_destination "Claude Code" "%CLAUDE_SKILLS%" "%CLAUDE_EXISTS%"
exit /b 0

:preflight_skill_hidden
set /a SKIPPED+=1 >nul
echo skip hidden: "%NAME%"
exit /b 0

:preflight_skill_no_manifest
set /a SKIPPED+=1 >nul
echo skip no SKILL.md: "%NAME%"
exit /b 0

:preflight_destination
set "PLATFORM_LABEL=%~1"
set "DESTINATION_ROOT=%~2"
set "DESTINATION_ROOT_EXISTS=%~3"
set "DESTINATION=%DESTINATION_ROOT%\%NAME%"
set "LINK_TARGET="
if "%DESTINATION_ROOT_EXISTS%"=="1" call :read_managed_link_target "%DESTINATION_ROOT%" "%NAME%"
if defined LINK_TARGET goto preflight_existing_link
if "%DESTINATION_ROOT_EXISTS%"=="1" if exist "%DESTINATION%\." goto preflight_existing_path
if "%DESTINATION_ROOT_EXISTS%"=="1" if exist "%DESTINATION%" goto preflight_existing_path
if "%WHAT_IF%"=="1" goto preflight_would_create
exit /b 0

:preflight_existing_link
if /I "%LINK_TARGET%"=="%SOURCE%" goto preflight_keep
>&2 echo warning: [%PLATFORM_LABEL%] existing junction has different target: "%DESTINATION%" points to "%LINK_TARGET%"
set /a ERRORS+=1 >nul
exit /b 0

:preflight_existing_path
>&2 echo warning: [%PLATFORM_LABEL%] existing non-junction path blocks sync: "%DESTINATION%"
set /a ERRORS+=1 >nul
exit /b 0

:preflight_keep
set /a KEPT+=1 >nul
echo [%PLATFORM_LABEL%] keep: "%NAME%"
exit /b 0

:preflight_would_create
set /a PLANNED_CREATED+=1 >nul
echo [%PLATFORM_LABEL%] would create: "%DESTINATION%" from "%SOURCE%"
exit /b 0

:preflight_prune
set "PLATFORM_LABEL=%~1"
set "DESTINATION_ROOT=%~2"
set "NAME=%~3"
if "%NAME:~0,1%"=="." exit /b 0
call :test_manifest "%SOURCE_SKILLS%\%NAME%"
if not "%MANIFEST_OK%"=="1" goto preflight_prune_candidate
exit /b 0

:preflight_prune_candidate
call :read_managed_link_target "%DESTINATION_ROOT%" "%NAME%"
if not defined LINK_TARGET exit /b 0
for %%I in ("%LINK_TARGET%\..") do set "LINK_PARENT=%%~fI"
if /I not "%LINK_PARENT%"=="%SOURCE_SKILLS%" goto preflight_keep_unmanaged
if "%WHAT_IF%"=="1" goto preflight_would_prune
exit /b 0

:preflight_keep_unmanaged
>&2 echo warning: [%PLATFORM_LABEL%] keep unmanaged junction: "%DESTINATION_ROOT%\%NAME%" points to "%LINK_TARGET%"
exit /b 0

:preflight_would_prune
set /a PLANNED_PRUNED+=1 >nul
echo [%PLATFORM_LABEL%] would prune: "%NAME%"
exit /b 0

:read_managed_link_target
set "LINK_ROOT=%~1"
set "LINK_NAME=%~2"
set "LINK_TARGET="
for /f "tokens=2 delims=[]" %%T in ('dir /a:l "%LINK_ROOT%\*" 2^>nul ^| findstr /L /C:" %LINK_NAME% [" ^| findstr /C:"<JUNCTION>" /C:"<SYMLINKD>"') do set "LINK_TARGET=%%T"
if not defined LINK_TARGET exit /b 0
rem Junction targets are listed as NT paths such as \??\C:\path.
if "%LINK_TARGET:~0,4%"=="\??\" set "LINK_TARGET=%LINK_TARGET:~4%"
for %%I in ("%LINK_TARGET%") do set "LINK_TARGET=%%~fI"
exit /b 0

:test_manifest
set "MANIFEST_OK=0"
set "MANIFEST_ATTR="
for %%A in ("%~1\SKILL.md") do set "MANIFEST_ATTR=%%~aA"
if not defined MANIFEST_ATTR exit /b 0
if /I "%MANIFEST_ATTR:~0,1%"=="d" exit /b 0
set "MANIFEST_OK=1"
exit /b 0

:ensure_root
set "ROOT_LABEL=%~1"
set "ROOT_PATH=%~2"
set "%~3=0"
if "%~4"=="1" exit /b 0
if exist "%ROOT_PATH%\." goto ensure_root_ready
mkdir "%ROOT_PATH%" >nul 2>&1
if errorlevel 1 goto ensure_root_failed

:ensure_root_ready
set "%~3=1"
exit /b 0

:ensure_root_failed
>&2 echo warning: [%ROOT_LABEL%] cannot create destination directory: "%ROOT_PATH%"
set /a ERRORS+=1 >nul
exit /b 0

:apply_skill
set "NAME=%~1"
if "%NAME:~0,1%"=="." exit /b 0
set "SOURCE=%SOURCE_SKILLS%\%NAME%"
call :test_manifest "%SOURCE%"
if not "%MANIFEST_OK%"=="1" exit /b 0
call :apply_destination "Codex" "%CODEX_SKILLS%" "%CODEX_READY%"
call :apply_destination "Claude Code" "%CLAUDE_SKILLS%" "%CLAUDE_READY%"
exit /b 0

:apply_destination
set "PLATFORM_LABEL=%~1"
set "DESTINATION_ROOT=%~2"
set "DESTINATION_READY=%~3"
if not "%DESTINATION_READY%"=="1" exit /b 0
set "DESTINATION=%DESTINATION_ROOT%\%NAME%"
if exist "%DESTINATION%\." exit /b 0
if exist "%DESTINATION%" exit /b 0
mklink /J "%DESTINATION%" "%SOURCE%" >nul
if errorlevel 1 goto apply_create_failed
set /a CREATED+=1 >nul
echo [%PLATFORM_LABEL%] create: "%NAME%"
exit /b 0

:apply_create_failed
>&2 echo warning: [%PLATFORM_LABEL%] failed to create junction: "%DESTINATION%" from "%SOURCE%"
set /a ERRORS+=1 >nul
exit /b 0

:apply_prune
set "PLATFORM_LABEL=%~1"
set "DESTINATION_ROOT=%~2"
set "NAME=%~3"
if "%NAME:~0,1%"=="." exit /b 0
call :test_manifest "%SOURCE_SKILLS%\%NAME%"
if not "%MANIFEST_OK%"=="1" goto apply_prune_candidate
exit /b 0

:apply_prune_candidate
call :read_managed_link_target "%DESTINATION_ROOT%" "%NAME%"
if not defined LINK_TARGET exit /b 0
for %%I in ("%LINK_TARGET%\..") do set "LINK_PARENT=%%~fI"
if /I not "%LINK_PARENT%"=="%SOURCE_SKILLS%" exit /b 0
rmdir "%DESTINATION_ROOT%\%NAME%" >nul 2>&1
if errorlevel 1 goto apply_prune_failed
set /a PRUNED+=1 >nul
echo [%PLATFORM_LABEL%] prune: "%NAME%"
exit /b 0

:apply_prune_failed
>&2 echo warning: [%PLATFORM_LABEL%] failed to prune junction: "%DESTINATION_ROOT%\%NAME%"
set /a ERRORS+=1 >nul
exit /b 0
