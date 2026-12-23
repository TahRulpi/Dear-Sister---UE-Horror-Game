DEAR SISTER - UE HORROR GAME
Unreal Engine 5.9 project, opened with HorrorHouse.uproject (large version: 5x the area)

Property 62.6 x 53.7 m. Living room and Maya's room 11.2 x 11.2 m, bedroom and kitchen 8.9 x 9 m,
hallway 4.5 x 13.5 m, bathroom 4.5 x 6.7 m, porch 6.7 x 4.5 m, cellar 11.2 x 9 m (stairs in the pantry).
Doors, stairs and furniture are normal human size.

FIRST START
1. Unzip anywhere, e.g. Documents\Unreal Projects\HorrorHouse
2. Double-click HorrorHouse.uproject. Leave it alone while "Building the Horror House..." runs.
   It imports the models and builds two maps, then shows the front view.
   Shaders keep compiling for a while after that, so the picture improves as they finish.

If it does not start by itself: Window > Output Log, switch the box to Python, and run
   import horror_house; horror_house.build()

VIEWS
"Horror House" menu at the top of the editor: 13 views, plus "Save a picture of every view"
(saved under Saved\Screenshots).
   L_House            full two-storey house
   L_House_Cutaway    roof and upper floor removed, rooms labelled, like the plan
   LS_HouseTour       camera tour of 12 views (Cinematics folder)

PLAY
Open L_Story and press Play to start at the front gate, walking in first person (WASD + mouse).
The First Person pack is installed and L_House / L_Story use its game mode.

DOORS AND GATES
Each one is its own actor with the pivot on the hinge. Rotate yaw to open or close it.

STORY MAP (Dear Sister)
   L_Story            the map you play. It loads L_House inside it and adds the story dressing:
                      boarded-up cellar door in the pantry, blood trail, writing on the mirrors,
                      Maya's phone / diary / voice recorder, smashed family photos.
   Made by Content/Python/story_house.py. Horror House menu > "Rebuild story dressing in L_Story"
   replaces only the pieces that script placed (tagged StoryGen); anything you add yourself stays.
   Lighting, fog and colour grading: horror_house.py MOOD, menu > "Re-apply horror mood to L_House".
   In play: E = use / look, F = flashlight. Bedroom door is locked; some bulbs are dead or flicker.

CHAPTERS (Content/Python/story_flow.py) - title cards, subtitles and the current objective on screen
   The game's name (GAME_TITLE) shows first, then Chapter One.
   1 The Phone Call      the call plays; when it ends you are at the gate
   2 The House           find Maya's phone, a smashed photo, and look at a mirror with writing on it
   3 What Happened...    Maya's diary (her desk) -> the key sewn into Mr. Buttons (teddy, her room)
                         -> the locked bedroom -> her voice recorder on the nightstand
   4 He Is Still Here    he wakes. The cellar has a new padlock; the key is on the study desk upstairs.
                         Follow the blood in the cellar to the boarded room: her belongings, her final tape
   5 The Truth           get out to your car in the driveway. The first time he grabs you, you confront
                         him with the tape and break free
   The Last Goodbye      plays by itself at the car, then THE END (stop Play to quit)
   Testing: START_CHAPTER = 3 (etc.) in story_flow.py starts there with earlier chapters done.
   The diary text and Maya's Chapter 3 recording are placeholder writing (DIARY, TEXT in story_flow.py;
   V_Maya_Recording1 in make_audio.py) - replace with your own words.

THE HUSBAND (Chapter 4)
   A black, slightly-too-tall figure asleep in the cellar. He wakes when Chapter 4 begins
   - "Somewhere below you, a door slams." In Chapter 5 he always knows roughly where she is.
   - roams the house and both floors, drifting toward her; opens any door in his way (he has the keys)
   - sometimes locks a door behind him for 40 s; kills lights near her every so often
   - hears doors and lamp switches she uses and comes to look; comes to the cellar door when she gets close
   - sees her up to 18 m with the flashlight on, 9 m with it off (about 130 degree view, line of sight)
   - chases a little faster than she walks; loses her after 4 s out of sight, searches, gives up
   - E on a wardrobe = hide inside; E on any bed = hide under it. Safe unless he watched her get in.
   - Caught = fade to black, and the story goes back to the start of Chapter 3 (front door, diary and
     teddy key to find again, bedroom and cellar locked, he is asleep in the cellar until Chapter 4).
   Tune speeds, ranges and timings in Content/Python/house_play.py, HUSBAND = dict(...).
   He walks the navmesh in L_Story (built by story_house.py, with links through the 1 m door frames);
   the pantry and cellar stairs are too tight for it, so he takes a fixed route there (CELLAR_ROUTE).
   Like the rest of house_play.py this is Python, so it runs in Play-in-Editor, not in a packaged game.

SOUND AND VOICES
   Play starts with Chapter 1's phone call (ring, Maya's whisper, the stranger, CALL ENDED), with subtitles.
   Set INTRO = False in house_play.py to skip it while testing. Then: house drone and random creaks; Maya's
   whisper the first time Lena steps into the hall; the phone buzzes; the recorder plays Maya's final tape
   (placeholder spot until the hidden room exists); doors creak and slam, locks click, bulbs pop; his
   footsteps, breathing, a heartbeat that rises as he gets close, stingers for the chase and the catch.
   Volumes: house_play.py VOLUME = dict(...). Subtitles: SUBTITLES.
   All sounds are made by SourceArt/AudioTools/make_audio.py into SourceArt/Audio (python make_audio.py).
   Voices are Windows text-to-speech, whispered / phone / tape processed: PLACEHOLDERS. To use real
   recordings, save WAVs with the same names in SourceArt/Audio, then Horror House menu > "Rebuild story
   dressing in L_Story" (it re-imports the audio). Lines for the ending (V_Maya_ThankYou, V_Maya_LoveYou)
   are made but not used yet.

WIDER HOUSE (SourceArt/LayoutTools/widen_house.py)
   Interior doorways 1.1 -> 1.55 m (frames and doors 1.4x), stair-top passage upstairs 1.3 -> 1.66 m,
   cellar stairs 0.87 -> 1.42 m, pantry wall moved 0.95 m into the kitchen. It edits SourceArt/Meshes and
   manifest.json, keeping the originals in SourceArt/Original (python widen_house.py --undo puts them back).
   After running it: "Rebuild house + both maps", then "Rebuild story dressing in L_Story".

NOTE
"Rebuild both maps" replaces L_House and L_House_Cutaway. Put your own edits in L_Story (or another map).

CONTROLS (Play inside the editor)
E = open/close, switch lamps, pick up/put down, look.  F = flashlight.

UPDATING FROM THE SMALL VERSION
Unzip the update over the project folder, restart Unreal, then Horror House menu >
"Rebuild house + both maps". It replaces both maps, so save any edits under another map name first.
