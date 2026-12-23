# The first move

A 2:46 film about Conway's Game of Life. Every turn of a game is lifted up and the next one is played underneath, so
the game's whole history becomes a solid object: the first move at the top, the present glowing on the floor. Every
scene is a real board played by the real rules, then path-traced in 4K at 60 frames a second.

| Folder | What is in it |
|---|---|
| `film/` | The game on the GPU, the path tracer, the scenes and camera moves, the render farm and the encodes |
| `sound/` | Narration (ElevenLabs), the score and the sound effects |
| `page/` | The web page: a streaming player, and a version of the game you can play in 3D |

## Rebuild it

You need Linux, an NVIDIA GPU, CUDA, ffmpeg, Python with numpy, scipy, Pillow and lupa, and an ElevenLabs key for the voice and
effects. Paths are fixed: `film/` goes in `/work/film` and `sound/` in `/work/score`. The largest scene, the city, takes 12 GB of GPU
memory for its board alone.

```bash
cd /work/film
python patterns.py                              # patterns that come with Golly, and the three boards cut from them
python glyphs.py                                # the numerals, from EB Garamond saved here as ebg.ttf
bash mk.sh                                      # builds ./film (and fetches Open Image Denoise)
python film.py try 1920 1080 60 96 @52,90       # two test stills, at 52 s and 90 s on the film's own clock
bash still.sh try
python film.py fin 3840 2160 60 256             # every frame's camera, light and time, as text
python farm.py fin                              # renders in one-second pieces on every GPU; run again to resume
python film.py gain 960 540 60 128              # for HDR: the same film once more, small, storing how bright each spot really was
GAIN=1 PER=3 python farm.py gain all 120
```

```bash
cd /work/score
python fetch.py && python bank.py               # instruments and church acoustics
python narr.py && python prime.py && python fxgen.py    # four takes of each line; best.json lists the ones used
python ticks.py && python score.py && python sfx.py && python mix.py
```

```bash
cd /work/film
gcc -O3 -march=native -ffast-math -fopenmp -o hdr hdr.c -lm
python deliver.py fin /work/score/mix.wav       # 4K, 4K HDR and 1080p MP4s, and the page's video parts, loop and stills in fin/give
python join.py fin - fin/film.md5 && python check.py fin   # proof that every rendered frame is in the film once and in order
```

## How it fits together

- `film.py` holds the whole film: each shot is a function from time to camera, light and turn number. `film.py` writes those out frame by
  frame, and `film.cu` renders whatever it is given.
- `film.cu` plays the board (`life.cuh`), stacks every turn into a sparse block of bits (`grid.h`) and traces light through it (`pt.h`).
  A square's heat is its age, so the glow is computed from the game and never painted.
- `sfx.py` and `score.py` read the same clock as the camera, so ticks, bells and hits land on the frame.
- `seeds.cu` searched random symmetrical first moves for ones that grow well; `city2.txt` is the city that came out of it.
- `hdr.c` gives the finished picture back the brightness that normal video cannot carry. Everything up to paper white stays as graded; hotter
  squares go up to about 1,000 nits.
- `join.py` and `check.py` prove that no frame is dropped, repeated or out of order.
- `player.js` streams the film in five-second parts and picks a size that the screen, the device and the line can carry. `film/film.json`, which
  `deliver.py` writes, lists the sizes. A size may name an address for each part (`files`); otherwise the parts are `film/ID-00.mp4` and up.

## Credits

The game is John Horton Conway's (1970). Patterns are by Bill Gosper, Dean Hickerson, Jason Summers, Paul Rendell, Brice Due, Dieter
Leithner, Helmut Postl, Tim Coe and Alan Hensel, from the collection that comes with [Golly](https://golly.sourceforge.io/). Instruments:
VSCO 2 Community Edition, and Salamander Grand Piano by Alexander Holm (CC BY 3.0). Church acoustics: Lars Palo. Numerals: EB Garamond.

Generated frames, audio and video are not kept in git.
