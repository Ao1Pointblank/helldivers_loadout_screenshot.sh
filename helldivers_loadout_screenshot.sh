#!/bin/bash

#usage: helldivers_loadout_screenshot.sh [--force]
#  --force : skip the active-window check (debug / testing outside the game)

FORCE=0
for arg in "$@"; do
  case $arg in
    --force) FORCE=1 ;;
  esac
done

###dependencies:
#  x11 desktop environment (soon will support wayland on cinnamon)
#  scrot
#  xdotool
#  xrandr
#  imagemagick
#  PySide6 & hd2_loadout_sorter.py
#  paplay for successful save audio cue

#detect window or quit
if [[ "$FORCE" -eq 0 ]] && [[ "$(xdotool getactivewindow getwindowname)" != "HELLDIVERS™ 2" ]]; then

###run these commands when HD2 is NOT the active window:
   echo "active window is not HD2; closing script. (use --force to bypass)"
#example of how to use this script as multi-purpose, when activated by keybind, depending on active window:
#   cinnamon-screenshot -i
   exit 1
fi

#date convention to use as the default title
timestamp=$(date +%m%d%y_%H%M)

#determine screen resolution
resolution="$(xrandr | grep '*' | awk '{ print $1 }')"

#apply values based on determined resolution using a dictionary
#each dictionary entry is 3 space-separated elements:
#  1: X,Y,W,H of the player-card screenshot (top-left + size)
#  2: X,Y,W,H of the smaller equipment/armor picker screenshot
#  3: vertical offset from the top of the first screenshot where the second is composited

declare -A resolutions=(
   ["3440x1440"]="512,252,562,1040 512,956,562,267 590"
   ["1280x800"]="35,125,282,522 35,476,282,136 291"
)

#check if the resolution is in the dictionary
if [[ -z "${resolutions[$resolution]}" ]]; then
   echo "Resolution $resolution unaccounted for. Please manually determine pixel coordinates and add them to the script."
   exit 1
fi

#split dictionary values into an array
IFS=' ' read -r -a scrot_values <<< "${resolutions[$resolution]}"

#use explicit .png extension for clarity
temp_file1=$(mktemp --suffix=.png)
temp_file2=$(mktemp --suffix=.png)

#capture main screenshot
scrot --autoselect=${scrot_values[0]} -o -F "$temp_file1"

#switch to equipment view & screenshot smaller rectangle
sleep 0.5; xdotool keydown r
sleep 0.5; scrot --autoselect=${scrot_values[1]} -o -F "$temp_file2"
sleep 0.5; xdotool keyup r

#check if files were created and are valid
if [[ ! -s "$temp_file1" ]] || [[ ! -s "$temp_file2" ]]; then
  echo "Error: Failed to capture screenshots."
  rm -f "$temp_file1" "$temp_file2"
  exit 1
fi

#composite using imagemagick
composite_tmp=$(mktemp --suffix=.png)
if ! magick "$temp_file1" "$temp_file2" -geometry +0+${scrot_values[2]} -composite "$composite_tmp"; then
  echo "Error: imagemagick composite failed."
  rm -f "$temp_file1" "$temp_file2"
  exit 1
fi

#hand off to the loadout sorter for (optional) retitling + filing
"${BASH_SOURCE[0]%/*}/helldivers_loadout_sorter.py" "$composite_tmp" \
    --prefill "loadout_$timestamp"

###cleanup
rm -f "$temp_file1" "$temp_file2"

#NOTE: composite_tmp is intentionally kept in /tmp as a temporary backup.
#the sorter copies (never moves) it into the loadout folders, so you can
#clean /tmp manually whenever you like. to auto-delete on success instead,
#uncomment:
#rm -f "$composite_tmp"
