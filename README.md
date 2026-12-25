# ⚠️ Cinnamon Wayland not supported yet:
Unfortunately, Scrot (which I use to capture relevant sections of the screen) does not work on Wayland.
The alternative tool for Wayland, Grim, does not work on Mutter-based compositors (thanks Gnome 😠).
This means I have three options:
- wait for the new ``cinnamon-screenshot`` to support geometry grabbing, and switch to that
- capture the entire framebuffer twice, then crop, then composite. I don't like this option, because it is bruteforcing a solution to a problem that should not exist.  
- use a gdbus trick i learned [in this issue](https://github.com/orgs/linuxmint/discussions/1765#discussioncomment-19800970) (this will be the route going forward)  


# ⚠️ Setting up this script will require some basic math skill (subtraction) and GIMP!

>Dependencies: 
``scrot, xdotool, xrandr, imagemagick, paplay (used by the new python app to play a save successful sound cue)``  
  
You will need to gather your own pixel coordinates to tell the script where to crop the images.  
I suggest using GIMP, which tells you precise coordinates when you hover over an image, and also has a measure tool which is useful for getting width and height of the areas to crop.  
  
If you have screenshots of your game, make an issue report and upload both you stratagem picker view and your equipment view, and I will attempt to add support for your screen resolution for you.  
Eventually I might update this script to just require coordinates, and not make people do the math to calculate width and heights.  
If you use a 3440x1440 or 1280x800 display, you are in luck. That is what I use and is already configured.  
  
The script will attempt to detect your screen res with xrandr, and use the appropriate settings.  
The script also will not run outside of Helldivers; it uses an xdotool command to get the active window name.  

Displayed below are the two regions which the script composites together:
<img width="1280" height="1133" alt="image" src="https://github.com/user-attachments/assets/cbbceefb-6edb-41fb-a25d-2c3a64dbfbbc" />  


# example result: 
<img width="562" height="1040" alt="loadout_040526_1454" src="https://github.com/user-attachments/assets/3de449fa-b834-435f-b40e-68784ba47cf4" />     

I have created an accompanying pyside6 based application for quickly naming and sorting loadouts as they are created:  
<img width="745" height="1125" alt="Screenshot 2026-12-25 13-18-47 787" src="https://github.com/user-attachments/assets/1de5acff-bd64-4d8a-a900-f84f5a597e0d" />


  
# TODO:
- ❎ change from ``X1,Y1,W,H1`` + ``X2,Y2,W,H2`` + ``Z (vertical offset)``  
  to: ``X1a,Y1a`` + ``X1b,Y1b`` + ``X2a,Y2a`` + ``X2b,Y2b`` + ``Z``   
  this may be impossible due to aspect ratio math. not actively working on making coordinate data easier to input.   
- add more resolution support (i need users' screenshots!)
- ✅ popup ~~YAD~~ Pyside6 window to sort loudouts by faction and rename them?
- auto-generate faction/subfaction folders (easy)
- cinnamon wayland support (cannot guarantee other DE wayland support due to different methods of capturing current window and screenshot regions)
- overlay small faction icons to the top corner of the loadout image, for better clarity
