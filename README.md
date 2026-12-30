# MID2MD — arranges any MIDI for the Mega Drive on its own

**[English](#english) · [Português](#português)**

<a id="english"></a>

## English

Inspired by MID2SMPS, but without requiring a MIDI pre-split into
channels: **MID2MD** reads any `.mid` file (GM/XG), classifies each
channel by musical function (most notable melody, bass, harmony,
arpeggio, rhythm, drums), distributes the notes across the target
driver's channels following Master System-style distribution rules,
and generates the importable file — with a full audit of what was
kept, discarded, and why.

> Why not "MID2SMD"? It differs by one letter from the existing
> **MID2SMPS** (ValleyBell's tool for Sonic 1, fixed mapping,
> requires MIDI pre-split into up to 10 channels), and `.smd` is
> already the Super Magic Drive ROM format. MID2MD says what it
> does: MIDI → Mega Drive (Genesis).

Author: **Andrew Lima**. MIT license (see `LICENSE`).
Version history: [`CHANGELOG.md`](CHANGELOG.md) (current: v0.1.0,
2026-12-28).
> **AI assistance notice:** MID2MD is Andrew Lima's project,
> developed with AI assistance (Muse). The ideas, musical rules,
> decisions and final verdict are his; the AI helped implement,
> measure and document.

An original example lives in `exemplos/` (a MIDI composed for this
repository plus the generated arrangement).

### Installation

MID2MD runs on **Windows, macOS and Linux** with **Python 3**
(3.10 or newer recommended). The core uses only the standard
library; optional features add optional tools (below).

**1. Install Python 3**

- Windows: download from [python.org](https://www.python.org/downloads/)
  and tick **"Add python.exe to PATH"** during setup.
- macOS: download from [python.org](https://www.python.org/downloads/)
  or `brew install python`.
- Linux: `sudo apt install python3` (Debian/Ubuntu),
  `sudo dnf install python3` (Fedora) or
  `sudo pacman -S python` (Arch).

Check it worked: `python3 --version` (on Windows, `python --version`).

**2. Download MID2MD**

```sh
git clone https://github.com/AndrewLimaOS/mid2md.git
cd mid2md
```

No Git? Use the green **Code → Download ZIP** button on GitHub and
unzip it anywhere.

**3. Run it**

Easiest: drag a `.mid` (or `.mod`, or audio) file onto the launcher
for your system — `MID2MD.bat` (Windows), `MID2MD.command` (macOS)
or `mid2md.sh` (Linux). It creates a `song-mid2md` folder next to
your file with the arrangement. On macOS/Linux, if the launcher
refuses to run, make it executable once: `chmod +x mid2md.sh`.

From the terminal:

```sh
python3 mid2md.py song.mid -o output_folder
# single-file zipapp, same options:
python3 mid2md.pyz song.mid -o output_folder
```

First test with the bundled original example:

```sh
python3 mid2md.py exemplos/vidro-e-sol.mid -o teste
```

**4. Optional tools, per feature**

- **ffmpeg** — audio guide in `.flac`/`.wav`/`.ogg`/`.m4a` and
  `.mp3`/`.flac` exports: [ffmpeg.org](https://ffmpeg.org/download.html),
  or `winget install ffmpeg` / `brew install ffmpeg` /
  `sudo apt install ffmpeg`.
- **Furnace Tracker** — renders `.vgm`/`.vgz`/`.wav` from the
  generated `.fur`: [github.com/tildearrow/furnace](https://github.com/tildearrow/furnace).
  Without it you still get the editable `.fur`.
- **Audio without MIDI** (transcription): `pip install -r requirements-mp3.txt`
- **Stems and vocals** (Demucs / Mel-Band Roformer separation):
  `pip install -r requirements-vocal.txt` — the vocal model is
  ~913 MB and separation on CPU is slow (minutes per song); this
  is optional and only used with `--vocal` or stem transcription.

**Common problems**

- "python is not recognized" (Windows): reinstall Python with
  **"Add python.exe to PATH"** ticked, or use the `py` launcher:
  `py mid2md.py song.mid`.
- macOS blocks the launcher: right-click → Open, once.
- No audio exports: install ffmpeg and Furnace (above); the `.fur`
  and audit are always generated.

### Philosophy: an arranger that listens and decides, not a mixer

> MID2MD must not just mix one MIDI with another: it has to listen
> to the original song and decide, like an arranger.

MID2MD **listens to the guide and judges**: it measures every source
against the MP3 (harmonic chroma + onset envelope), **selects** a
single main source for melody+bass+harmony, **rejects** incompatible
sources or tracks (recording why), **aligns** key, offset and tempo,
and **filters** harmony notes that clash with the chord on strong
beats. Blind mixing of MIDIs is never the default: with `--mp3`,
that judgment (strict mode) is the default behavior; without an
MP3, merging harmony from another source also requires proof of
harmonic compatibility. The AI part is **transcription** (Basic
Pitch, when the input is audio) plus **musical judgment by
analysis** (chroma/onsets/harmony). It is not generative AI and does
not promise 1:1 timbre — it promises measured, auditable musical
decisions, with everything rejected always visible.

### How to use

```sh
# DualPCM profile (Furnace): editable .fur + audio/VGM exports
python3 mid2md.py <input.mid> -o <output_dir>

# Classic mono PCM profile (YM2612 channel 6 = 1 DAC, no DualPCM)
python3 mid2md.py <input.mid> -o <output_dir> --driver pcm

# SMPS profile (Sonic 1): .bin + SMPS2ASM .asm for disassemblies
python3 mid2md.py <input.mid> -o <output_dir> --driver smps
python3 mid2md.py <input.mid> -o <output_dir> --driver smps --loop

# MIDI + audio guide: strict mode + REFINEMENT against the guide
# are the DEFAULT (proven main source, rejections, harmonic
# filter, structure/dynamics/drums/timbre/pan/echo measured
# against the guide); --sem-refinar turns refinement off;
# --sem-estrito goes back to free mixing (not recommended).
# The guide may be .mp3/.flac/.wav/.ogg/.m4a (decoded via ffmpeg);
# --guia is an alias for --mp3, e.g. --guia <guide.flac>
python3 mid2md.py <input.mid> --mp3 <guide.mp3> -o <output_dir>
python3 mid2md.py <input.mid> --guia <guide.flac> -o <output_dir>
python3 mid2md.py <input.mid> --mp3 <guide.mp3> --sem-refinar -o <output_dir>

# Optional vocals: the guide's voice, separated with Mel-Band
# Roformer, playing on DualPCM's PCM2 (see below)
python3 mid2md.py <input.mid> --mp3 <guide.mp3> --vocal -o <output_dir>

# Several MIDIs of the same song (best-instrument selection)
python3 mid2md.py a.mid b.mid c.mid -o <output_dir>
python3 mid2md.py a.mid --midi b.mid --mp3 guide.mp3 -o <output_dir>

# MP3/audio without MIDI: stems (vocals/bass/drums/other) + per-role
# transcription are the DEFAULT when the separator is installed
python3 mid2md.py <input.mp3> -o <output_dir>
python3 mid2md.py <input.mp3> --sem-separar -o <output_dir>  # whole mix
python3 mid2md.py <input.mp3> --vocal -o <output_dir>  # + real voice on PCM2
```

Windows/Mac/Linux: the core (arrangement + `.fur`/`.bin`/`.asm` +
audit) is Python 3 standard library only — no pip, no Furnace, no
ffmpeg. Ways to run it:

| Form | How |
|---|---|
| Script | `python3 mid2md.py ...` (Windows: `py mid2md.py ...`) |
| Single file | `python3 mid2md.pyz ...` (zipapp, tested on Linux) |
| Executable | `MID2MD-win.exe` / `MID2MD-macos` / `MID2MD-linux` (PyInstaller, via CI — see below) |

Audio/VGM exports (DualPCM profile) are **optional**: if Furnace
Tracker is installed, the CLI finds it (PATH, common locations per
OS, `--furnace <path>` or `$FURNACE_BIN`) and generates
`.wav`/`.vgm`/`.vgz`; `.mp3` and `.flac` (lossless, same duration)
come from the WAV via ffmpeg (`--ffmpeg`/`$FFMPEG_BIN`), in both
profiles (in SMPS the render is an audible Furnace preview, file
`<name>-smps-preview.fur`; the game file remains `.bin`/`.asm`).
Without them, the `.fur` and the audit are generated anyway and the
warning says exactly what was missing. `--sem-exports` skips this
step. (Flag names are in Portuguese: `--sem-*` means "without",
`--separar` means "separate", `--refinar` means "refine",
`--estrito-mp3` means "strict to the MP3".)

#### Outputs per profile

**DualPCM** (11 channels: FM1–FM5 + PCM1/2 on YM2612 channel 6,
PSG1–PSG3 + SN76489 noise):

| File | What it is |
|---|---|
| `<name>-md.fur` | editable Furnace module (master format) |
| `<name>-md.vgm` / `.vgz` | *direct stream* VGM (required for DualPCM); also works for XGM2/SGDK |
| `<name>-md.wav` / `.mp3` / `.flac` | full render (FLAC lossless) |
| `<name>-md-amostra60.mp3` | first up to 60 s for a quick listen |
| `auditoria.json` | full arrangement audit |

**Mono PCM** (10 channels: FM1–FM5 + 1 DAC on YM2612 channel 6,
PSG1–PSG3 + noise): same outputs as DualPCM (`.fur`/`.vgm`/audio),
for games/drivers without DualPCM. A single PCM means
kick/snare/tom/crash compete for the same channel by priority
(kick > snare > crash > clap > tom); hats/ride stay on noise. What
is lost vs DualPCM is measured in the audit (same-step drum
conflicts).

**SMPS** (Sonic 1 format: 5 FM + 1 DAC + PSG1/2 + PSG3 noise):

| File | What it is |
|---|---|
| `<name>-smps.bin` | binary SMPS song (pointers relative to start, embedded FM voices) |
| `<name>-smps.asm` | same arrangement as editable SMPS2ASM for Sonic 1/2/3K disassemblies and Flamedriver |
| `auditoria-smps.json` | audit + structural validation of the `.bin` |
| `<name>-smps.wav` / `.mp3` / `.flac` | audible preview of the SMPS arrangement (Furnace render) |

Options: `--titulo "..."` (title), `--amostra-seg N` (sample
seconds), `--sem-exports`, `--driver dualpcm|pcm|smps`, `--loop`
(SMPS: infinite loop; default stops at the end), `--mp3 <guide>`,
`--mp3-mix`, `--estrito-mp3` (explicit; already the default with
`--mp3`), `--sem-estrito` (free mixing, not recommended),
`--refinar` (explicit; already the default in strict mode with
`--mp3`), `--sem-refinar`, `--sem-preencher` (no channel fill),
`--sem-reforco-pcm` (no PCM drum reinforcement), `--separar`,
`--vocal` (optional, see below), `--vocal-modelo`, `--vocal-limiar`,
`--vocal-stem`, `--furnace <path>`, `--ffmpeg <path>`.

#### Every channel working (musical fill)

No melodic channel sits idle when there is material: besides the
natural harmony overflow into the PSGs, the fill (default in the
dualpcm/pcm profiles, `--sem-preencher` turns it off) only occupies
gaps, never stealing a channel, never sacrificing melody/bass, and
never inventing a note outside the source's current chord:

| Channel | Role |
|---|---|
| FM1 | melody |
| FM2–FM4 | countermelody/harmony/rhythm (chord split into real voices: third on one FM, fifth on another; hard L/R pan on harmony) |
| FM5 | bass |
| PCM1 / mono PCM | kick (foundation) |
| PCM2 | snare/tom/crash/clap |
| PSG1 | arpeggio of the current triad (root/third/fifth, the Master System lesson) in the gaps |
| PSG2 | melody double/echo at the octave, low volume |
| PSG3 | square bass double (body) when the guide is heavy in the low end or PSG3 is idle; Latin percussion |
| Noise | supporting hats/ride/crash |

The audit carries `canais_alvo.ocupacao_antes_pct` /
`ocupacao_depois_pct` (% of active steps per channel) and the
created notes by type. PCM drums get volume/body reinforcement by
default (saturation + sustain tail on the samples, volume column at
the ceiling, FM sine-drop layer on the kick and short noise on the
snare when a channel is free at that step; `--sem-reforco-pcm`
restores the previous behavior) — drums that exist on paper but
cannot be heard in the mix are a defect, not a style.

### Using MP3

**Together with the MIDI (guide):** the MP3 is the reference the
arrangement must follow — and **strict mode is the default**
whenever `--mp3` is present (the `--estrito-mp3` flag exists as the
explicit form; `--sem-estrito` turns it off and returns to free
mixing, **not recommended**). In strict mode, every source is
measured against the guide (chroma in 0.5 s frames with a search
over offset −10..+10 s, transposition −6..+6 semitones and time
scale; onset correlation; estimated key; internal dissonance). A
**single main source** provides melody+bass+harmony; another source
only enters for a function missing from the main one **and** with
harmonic proof (chroma against the MP3 and strong-beat clash not
getting worse); **merging harmony from different sources is
forbidden**. Offset/transposition/scale are only applied with
measured gain. After allocation, a **harmonic-fit filter** moves or
removes harmony/countermelody/rhythm notes on strong beats that
clash (semitone/tritone against root/third) — melody and bass are
never altered. Per-source diagnostics, rejections with reasons, and
dissonance before/after live in `fontes.json`/`auditoria.json` and
are printed to the terminal: the judgment is visible, not just the
result. If no source matches the MP3 well (low chroma), the program
says so — the MP3 is probably another version/arrangement, and
following it strictly means transcribing the MP3 and using the
transcription as the main source.

```sh
python3 mid2md.py song.mid --mp3 guide.mp3 -o out             # strict + refinement (default)
python3 mid2md.py song.mid --mp3 guide.mp3 --sem-refinar -o out
```

It also generates `guia-mp3.json` with guide vs MIDI duration
(warning if they diverge by >2 s or >3%), RMS loudness per bar and
per 4-bar section, spectral centroid (brightness), and low/high
energy. The guide may be `.mp3` or `.wav` (`.wav` needs no ffmpeg;
MP3 uses ffmpeg to decode). With the launchers, drag the `.mid` and
the `.mp3` together.

#### Refinement against the guide (default in strict mode)

After choosing the source and filtering clashes, MID2MD runs a
**measurement-guided refinement cycle** against the base MP3
(`--refinar` is the explicit form; `--sem-refinar` turns it off and
restores the previous behavior). Every step records before/after in
`auditoria.json`/`guia-mp3.json` (`refinamento` key) and in the
terminal:

1. **Structure/duration** — DTW alignment of per-bar chroma between
   guide and source. A guide passage with no counterpart only
   becomes a **repetition of a MIDI section** with chroma
   similarity ≥ 0.82 and compatible dynamics (on a loop tie, the
   most recent occurrence repeats). Outro/applause/room noise at
   the end of the recording is identified (high high-frequency
   energy, falling dynamics) and **not invented** — the source
   duration is kept and the report says what the extra material is.
2. **Dynamics and per-note expression** — per-bar guide factor
   (RMS vs median, smoothed, 0.7–1.15) multiplied by the guide's
   loudness at each melody/bass note onset (exponent 0.25, clamped
   0.88–1.10; melody with an audible floor). Soft intros and loud
   choruses follow the guide without flattening. With refinement,
   `--mp3-mix` is not applied again.
3. **Drums against the guide** — kick (low) and snare (high) onsets
   detected in the guide are compared with the arrangement's hits
   (±1 step tolerance, precision/recall recorded). A strong guide
   hit that is missing is added on the grid (only flux ≥ p80, cap
   of 15% of existing hits); an arrangement hit in a bar where the
   guide has no drums **and is quiet** (intro or far below the
   median) is turned down ×0.7. Conservative thresholds: weak
   detection in the middle of the song does not erase good drums.
4. **Iterative timbre/brightness** (DualPCM with exports) — renders
   a passage of up to ~120 s in Furnace, measures spectral centroid
   and band energy (low/mid/high) per bar of render vs guide,
   adjusts safe global parameters (FM modulator TL = brightness,
   feedback, PSG/noise/bass/harmony volume; melody only drops 1–2
   columns against clipping) and re-renders up to 3 times, keeping
   the **best measured** result (spectral distance + peak penalty).
   If it does not improve, it reverts to the base settings. In
   SMPS, structure/dynamics/drums apply to the `.bin`/`.asm` and
   pan/echo appear in the preview.
5. **Hardware space/stereo** — the guide's width and L/R balance
   (including per band) decide the **hard pan** of
   harmony/countermelody/arpeggio/rhythm on the FM channels
   (effect `80xx`: `00` left, `FF` right), respecting the source
   MIDI pan at the extremes; melody/bass/drums stay centered and
   the Mega Drive PSG is mono. If the guide's tail is reverberant
   (stereo guide with measured tail ≥ 0.40), a **short, quiet PSG
   echo** (~0.35 s, volume 8/15) joins behind the melody, only on
   a free support channel.

Honest limit: "more perfect against the MP3" = measurably closer in
structure, dynamics, drums and brightness. FM timbre remains an
approximation of the recorded instrument and, without `--vocal`
(below), the recording's vocal becomes FM melody, not voice.
Without Furnace, steps 1–3 and 5 still run; only the timbre
iteration is skipped and recorded.

#### Vocals on DualPCM (optional: `--vocal`)

With `--vocal`, the guide's voice is separated with **Mel-Band
Roformer** (`vocals_mel_band_roformer.ckpt` via
[audio-separator](https://github.com/nomadkaraoke/python-audio-separator)/UVR)
and plays **for real on DualPCM's PCM2**, at 13,750 Hz, in per-bar
chunks aligned to the grid and to strict mode's offset:

```sh
python3 mid2md.py song.mid --mp3 guide.mp3 --vocal -o out
# optional adjustments:
python3 mid2md.py song.mid --mp3 guide.mp3 --vocal \
    --vocal-limiar 0.3 --vocal-modelo other_model.ckpt -o out
# already have the voice separated? skip Roformer:
python3 mid2md.py song.mid --mp3 guide.mp3 \
    --vocal-stem voice.wav -o out
```

Arrangement rules with vocals:

- **Substitution**: where there is voice, only the voice plays the
  lead role — FM melody, counter-melody, high-register harmony
  from lead families (sax/reed/brass/solo strings) and PSG melody
  double/echo step aside, with no doubling or alternating against
  the phrase. In instrumental passages, the FM melody returns.
- **Drums**: kick stays on **PCM1**; snare/tom/crash/clap move from
  PCM2 to the **noise** channel in vocal bars (winning over
  hat/ride on the same step) and return to PCM2 where there is no
  voice.
- **Per-bar vocal map**: a bar counts as "with vocal" if the
  separated voice's RMS is ≥ `--vocal-limiar` (default 0.35) of the
  strongest bar, with an absolute floor against noise. Map,
  removals, migrations and sizes live in `auditoria.json` (`vocal`
  key) and in the terminal.
- **Mix**: the band is turned down a little (FM/PSG/noise/drums)
  so the voice sits in front; the voice goes through gentle
  compression and saturation for intelligibility on PCM.
- Only in the **DualPCM** profile, with an `--mp3` guide or with
  audio-only input (voice from the stem separation).
  In mono PCM the voice would take the only PCM and the whole drum
  kit would fall to noise; in SMPS there is no voice sample — in
  those profiles the program stops with a clear error. **Off by
  default**: without `--vocal`, the result is bit-for-bit the same
  as before.

Requirements: `pip install -r requirements-vocal.txt`
(`audio-separator[cpu]`; heavy, brings PyTorch and downloads the
~913 MB model on first run). On CPU, separation takes **minutes per
song**; the stem is **cached by guide hash + model**
(`~/.cache/mid2md/vocal/`, or `$MID2MD_VOCAL_CACHE`) and running
the same song again does not separate it twice. Without the
separator installed, the program stops with the exact install
command, generating no fake file.

Honest limits: 13,750 Hz is DualPCM's ceiling — the body of the
voice remains, brightness and sibilance above ~6.9 kHz are cut
(chip lo-fi, recognizable and charming, not the recording). The
full-song vocal sample is **megabytes**: it fits in a
`.vgm`/demonstration, not in a period ROM; for a game, the way is
a short sung phrase. And the **rights to the extracted voice belong
to whoever recorded it** — private/study use; publishing is the
publisher's decision and risk.

**Without MIDI (stem transcription):** pass the audio as input.
With the separator installed, the default separates the stems
(vocals/bass/drums/other) and transcribes **each role in its
place**; without a separator it falls back to the whole mix with a
declared warning (`--separar` explicitly requires the separator
and stops with install instructions; `--sem-separar` forces the
mix).

```sh
python3 mid2md.py song.mp3 -o out            # stems (default) + arrangement
python3 mid2md.py song.mp3 --sem-separar -o out  # whole mix
python3 mid2md.py song.mp3 --vocal -o out    # + real voice on PCM2
```

Transcription is done by **Basic Pitch** (Spotify), which must be
installed — MID2MD detects the executable/module (including a
`.venv-mp3` next to the program) and, if not found, stops with the
exact install command, generating no fake file:

```sh
# Windows
py -m pip install "basic-pitch[onnx]"
# Mac/Linux
python3 -m pip install 'basic-pitch[onnx]'
```

The `[onnx]` variant avoids the heavy TensorFlow; Python 3.10/3.11
recommended. `pip install -r requirements-mp3.txt` also works.
Stems come from **Demucs htdemucs** via audio-separator (the same
installer as `--vocal`; the classic `demucs` executable is also
detected; `--separar-modelo htdemucs_ft.yaml` is more accurate and
slower, `htdemucs_6s.yaml` also separates guitar and piano).
Separation is **cached by audio hash**. Each role is transcribed
in its place: **vocals → melody**, **bass → low monophonic bass
line**, **other → harmony** (without doubling melody/bass note
for note) and **drums → onsets detected from the stem** by band
(low = kick, mid/high = snare, weak high = hat; no Basic Pitch).
Tempo is **estimated from the drum stem** so the grid lands on
the beat (`--bpm` overrides). With `--vocal` together, the stem
voice plays on PCM2 replacing the FM melody where it sings. The
output keeps **`transcrito.mid`** for you to review and fix
before trusting the arrangement: it is a draft, never 1:1.

Measured on a 31 s worship chorus excerpt (MP3 only, against the
same song's reference MIDI; melody compared at the voice's
octave): **with stems** melody precision 30.7%/recall 47.7%,
bass 21.6%/35.5%, snare 75%/100%, kick 24.4%/76%, estimated BPM
exact (62.0); **without stems** (mix) melody 7.4%/35.4%, bass
2.6%/25.8% and zero drums. Limits: pedal hat/ride in the stem
often become kick (low-end leakage), harmony transcribed from
the "other" stem is the weakest part (complete triad ~37% in
both modes on that excerpt), and ghost notes/octave errors
happen. On the mix test (render transcribed back to MIDI):
precision 61.8%, recall 35.8%. With the launchers, drag just the
`.mp3`/`.wav`.

To import into modifiable games, see
[`docs/compatibilidade.md`](docs/compatibilidade.md) (Portuguese):
coverage is by **driver family** (SMPS, GEMS, Echo, Fractal,
MDSDRV, XGM2, Furnace/DefleMask, VGM) — there is no universal
patch, because inserting into a specific ROM depends on that game's
disassembly/space. MID2MD generates each family's importable file
plus the guide.

#### Custom patches: DX7 SysEx and ripped instruments (`--patch`)

Bring your own timbre instead of the built-in family patch —
DX7 SysEx banks, instruments ripped from Mega Drive games, or
patches from your own synths:

```bash
# patch on the melody (selector by name or number inside a bank)
python3 mid2md.py song.mid --patch bank.syx:"E.PIANO 1" -o out
# swap one family/function
python3 mid2md.py song.mid \
  --patch-familia piano=bank.syx:"E.PIANO 1" \
  --patch-familia cordas_ensemble=bank.syx:"STRINGS 1" \
  --patch-familia baixo=ripped.tfi -o out
# a personal folder: files named after the family/function
# (piano.syx, melodia.tfi, baixo.opm, coro.fui...)
python3 mid2md.py song.mid --patches my-patches/ -o out
```

Supported formats: **`.syx`** Yamaha DX7 (32-voice VMEM bank and
single-voice VCED), **`.fui`** Furnace FM, **`.opm`** VOPM/YM2151,
**`.tfi`** TFM Music Maker, **`.dmp`** DefleMask Genesis preset.
GenMDM SysEx and `.wopn`/`.vgi`/`.y12` are not supported yet.
The audit (`patches_personalizados`) records which patch went to
which family/function, its origin file and the conversion note;
the instrument keeps the patch's name in the `.fur`. Without a
patch request, output is bit-for-bit identical to before.

**DX7 conversion is a translation, not identity.** The DX7 has 6
operators; the YM2612 has 4. MID2MD preserves
**modulator→carrier pairs** — the FM character lives in the pair
(the E.PIANO 1's 14× tine is the OP2→OP1 pair) — scoring each
pair by carrier level and modulator character (high ratio and a
decaying attack envelope count more than level alone). Two pairs
become YM alg 4, one pair plus two carriers alg 6, a
single-carrier chain/branch alg 0/2, and additive alg 7.
Modulator levels and feedback are rescaled for the YM2612 (its
scale saturates well before the DX7's) and the 4-stage envelope
is mapped onto AR/DR/D2R/SL/RR preserving high sustain and
gradual decay. LFO, pitch EG and keyboard level scaling have no
equivalent and are dropped. The result keeps the patch's
character, but it is a 4-operator reading of a 6-operator
voice: a third detuned pair, for example, does not fit.

Where to get patches legally: your own synths' dumps, banks you
bought or that are freely shared (for example the DX7 VRC banks
at yamahablackboxes.com, VRC101–VRC112), and instruments you rip
from your own games/tools (Furnace/DefleMask export `.fui`/`.dmp`).
This repository ships no third-party patches.

### Program sample (`--sample-programa`)

`--sample-programa 55=Impact_Hit.sf2` plays a real sample (SF2
preset of that program, or a .wav) on PCM for that GM program's
notes instead of the FM patch — e.g. your own Impact Hit where
the MIDI has Orchestral Hit. It has PCM priority, the channel
stays reserved for 4 steps so drums do not cut its tail, and
SF2 root key/tuning/attenuation are honored. Guitar channels
that turn into a solo in a section are likewise promoted to FM
counter-melody with the guitar patch, never left as quiet PSG:
same-pitch plus octave-up FM doubling at full volume, octave-up
PSG doubling, and strong accompaniment ducking (the rhythm
guitar's volume floor drops with the ducking, so it cannot mask
the solo with the same distortion timbre).

### Tracker .mod: sample -> instrument translator (`--mod-sample`)

```sh
# ProTracker .mod (4-channel M.K. and 6/8-channel variants):
# samples are translated one by one (see below)
python3 mid2md.py song.mod -o out
python3 mid2md.py song.mod --mod-sample pcm -o out  # force PCM
python3 mid2md.py song.mod --mod-sample fm -o out   # force FM
```

A tracker has no GM instruments, it has **samples** — so MID2MD
has a **sample -> instrument translator**: it analyzes each sample
(name, length, loop, envelope, spectrum, noise vs. tone) and
decides, with the reason recorded in the audit (`mod.decisoes`):

| Sample | Decision (`auto`) | Why |
|---|---|---|
| drums by name, or short percussive/noisy | **drum PCM/noise** | kick on PCM1, snare on PCM2, hat/ride on noise — the real sample at 13,750 Hz |
| short melodic one-shot (< 0.4 s, no loop) | **PCM** | the real sample preserves the attack (budget: 2 channels, drums first) |
| sustained melodic with loop | **approximate FM patch** | spectral analysis (fundamental, harmonics, envelope) builds a 4-op FM patch imitating the character |
| square wave with loop | **PSG** | the SN76489 square is the natural translation |
| long sample without loop | **approximate FM** | whole-sample PCM would blow the budget/memory |

`--mod-sample pcm|fm` forces the path (percussion stays on drums).
Tracker effects: volume (Cxx/Axx), speed/tempo (Fxx), position
jump (Bxx), pattern break (Dxx), note cut/delay (ECx/EDx), sample
offset (9xx) and portamento/slide approximated in pitch are
applied; arpeggio (0xx), vibrato (4xx/6xx), tremolo (7xx) and pan
(8xx) do not translate to the sixteenth-note grid — they are
counted in the audit, not faked. Honest limits: an FM patch from a
sample is **not cloning** (formants/noise do not become FM); long
PCM samples are truncated at 1.2 s (declared); sample rights
belong to whoever made the .mod, and the arrangement carries the
PCM samples it decided on. XM/IT/S3M are a next step. An original
example module is in `exemplos/vidro-e-sol.mod`.

**Sample tuning calibration:** a .mod sample declares no base
note — the tracker period only sets the playback ratio, and each
sample was recorded/synthesized at its own tuning, so instruments
can sound semitones/octaves away from the written note, each in a
different key. The translator measures each melodic sample's real
fundamental at the base rate (harmonic-sum spectrum + autocorrelation,
finetune included) and shifts its notes by the measured integer
semitones (residual cents recorded in `mod.decisoes[].afinacao`);
melodic PCM gets the corrected base note, and drum PCM replays at
the written period's ratio (a drum written at C-3 plays at double
rate, as in the tracker). Noisy samples without a confident
fundamental keep the written note, declared in the audit.

### Several MIDIs of the same song

Pass two or more `.mid` files (positional, or repeating `--midi`).
**With `--mp3`, strict mode applies** (above): one main source
proven against the guide and rejections recorded — no merging
everyone's harmony. **Without MP3**, scoring selection with harmonic
proof applies: every track of every source is classified by
function and scored by notability, completeness (covered duration),
healthy density, velocity and **consensus** (a note appearing in 2+
sources is worth more). With `--mp3 guide.mp3`, scoring also gains
correlation of the track's onsets with the guide's per-bar dynamics
and register compatibility with the guide's brightness — the MP3
helps choose the source closest to the original.

Automatic alignment: common grid at the first MIDI's BPM (or
`--bpm N`), initial offset from the first onset, and transposition
detected by pitch-class histogram (a source in another key is
transposed to the reference key; confidence recorded). Melody,
bass, countermelody and rhythm come from **a single source**
(phrasing intact, no note-by-note Frankenstein); harmony from
another source only merges with **proof of harmonic compatibility**
against the reference (strong-beat clash may not worsen by more
than 2 points; rejection recorded in `fontes.json`), with exact
dedupe, and drums merge with dedupe (kick/snare win conflicts in
the allocator). Everything is in `fontes.json`: which file each
function came from, every candidate's score, and why the winner
won.

Limits: sources with very different tempo/structure align poorly
(check offset/confidence/duration in `fontes.json`); the MP3 guide
helps choose, it does not guarantee 1:1 timbre. With the launchers,
drag several files at once (`.mid`s and, if you want, an `.mp3`
guide).

### Layered architecture

1. **Own MIDI parser** — formats 0/1, *running status*, note
   on/off, program change + banks (GM/XG), CC7 volume, CC11
   expression, CC10 pan, CC64 sustain (note held until the pedal
   lifts), pitch bend (counted/reported), tempo map, time
   signature, track names, SysEx (counted).
2. **Musical analysis** — each MIDI channel is classified by
   function: melody (highest "notability": register, velocity,
   monophony, program family, density, track-name hint), bass,
   countermelody, harmony, arpeggio, rhythm, drums (channel 10 or
   XG drum bank).
3. **Voice allocator per driver profile** — Master System-style
   rules, generic for any profile (`PERFIS` in the code):
   - fixed function per channel (e.g. DualPCM: FM1 melody, FM2
     countermelody/harmony, FM3 harmony, FM4 harmony/rhythm, FM5
     bass, PCM1 kick, PCM2 snare/tom, PSG1–3 overflow/echo, noise
     hi-hat; SMPS: same with 1 DAC and PSG3 noise);
   - stable decision per 4-bar section: the same chord voice
     returns to the same target channel — a chord is never cut in
     the middle of a section (the Synth Brass lesson);
   - per-note priority: melody > bass root > third > fifth >
     countermelody > harmony > rhythm > arpeggio; the chord role
     (third/fifth/root/extension) counts;
   - *voice-stealing* only from lower priority, never from
     melody/bass;
   - exact duplication already sounding is discarded; excess notes
     double on PSG (with octave transposition if outside the
     SN76489's useful range) or are discarded — **everything is
     accounted for** in the audit.
4. **Timbres** — GM/XG program → family/subfamily → 4-operator FM
   patch (full table below), with dedicated subfamilies (nylon
   guitar, harpsichord, Hammond vs church organ, solo vs ensemble
   strings, choir, acoustic vs electric bass, trumpet, sax,
   clarinet…). A distorted-guitar melody uses the *lead* patch
   (presence over the backing). **Volume**: Furnace's volume column
   is exponential (~0.75 dB/unit on FM/PCM, ~2 dB on PSG, measured
   by rendering isolated notes) — each function has a high base
   (melody 124, bass 121, harmony 108…) and velocity/CC only
   modulate around it, with an audible floor. Mapping velocity
   linearly to 18–127 threw drums and soft notes 10–40 dB below the
   ceiling (that was drums vanishing in the mix: kick peak
   −21 dBFS, noise RMS −70 dBFS against −18.6 dBFS for the full
   render).
5. **Per-driver writers**:
   - `.fur` writer validated by rendering in Furnace: format v219,
     chips `0xBE` (YM2612 DualPCM) + `0x03` (SN76489), 64-row
     patterns with deduplication, row = sixteenth note. Measured
     calibration on Furnace 0.6.8.3: with *virtual tempo* 150/150,
     `ticks per second` needs twice the naive formula, otherwise
     the render comes out at half tempo.
   - Sonic 1 SMPS per the scene's public documentation (Flamewing's
     SMPS2ASM): header with FM count (6, including DAC)/PSG (3),
     tempo divider + main chosen to match the BPM
     (frames/unit = divider × main/(main−1) at 60 Hz), embedded
     25-byte FM voices (S1 driver operator order), DAC `$81`
     kick/`$82` snare/`$83`+`$88`–`$8B` timpani, PSG3 noise
     (`F3`), hard pan per FM channel from the MIDI pan, per-note
     volume via `E6`/`EC`, basic modulation if the melody source
     uses CC1, optional loop via `F6`. The `.asm` comes from the
     same notes (SMPS2ASM macros), ready to assemble with
     `SonicDriverVer` 1/2/3/5 depending on the target game/driver.

### Instrument translation (GM/XG → Mega Drive)

No instrument falls into a wrong generic patch or vanishes without
a record: the audit carries `instrumentos_traducao` (program, GM
name, family, patch, function, destination channel, notes
in/kept) and `alocacao.bateria_traducao` (GM percussion note →
type). The 16 GM families:

| GM programs | Family | FM patch |
|---|---|---|
| 0–3 piano | piano | FM piano (fast attack, piano decay) |
| 4–5 electric piano | epiano | FM epiano |
| 6 harpsichord / 7 clavinet | cravo / clav | FM harpsichord / clav (short, bright) |
| 8–15 chromatic percussion | celesta/sino/marimba/harpa | FM celesta, bell, marimba, harp |
| 16–18 Hammond/rock organ | orgao_hammond | additive FM organ (alg. 7) |
| 19–20 church/reed organ | orgao_igreja | soft FM organ, slow attack |
| 21–23 accordion/harmonica | acordeao | FM accordion |
| 24–25 nylon/steel guitar | violao | FM acoustic guitar |
| 26–27 jazz/clean guitar | guitarra_limpa | FM clean guitar |
| 28 muted / 29–31 distortion | muted / dist | FM muted / dist |
| 32 acoustic bass | baixo_acustico | FM acoustic bass (body, little brightness) |
| 33–37 electric/slap bass | baixo_eletrico | FM electric bass (pick) |
| 38–39 synth bass | baixo_synth | FM synth bass |
| 40–44 solo strings | cordas_solo | FM solo strings |
| 45 pizzicato / 46 harp / 47 timpani | pizzicato/harpa/percussivo | dedicated FM |
| 48–51 ensemble/synth strings | cordas_ensemble | FM ensemble (slow attack, behind) |
| 52–54 choir/voice | coro | FM choir |
| 55 orchestra hit, 61–63 brass | brass | FM brass |
| 56/59 trumpet, 57/58/60 trombone/tuba | trompete/trombone | dedicated FM |
| 64–67 sax, 68–70 oboe/bassoon, 71 clarinet | sax/reed/clarinete | dedicated FM |
| 72–79 winds (flute etc.) | flauta | FM flute |
| 80–87 synth lead | lead | FM lead |
| 88–95 synth pad | pad | FM pad |
| 96–103 synth effects | fx_synth | FM fx (approximation) |
| 104–111 ethnic | etnico | FM ethnic (approximation) |
| 112–119 melodic percussion | percussivo | FM percussive |
| 120–127 sound effects | fx_synth | documented approximation |

Distribution and presence are measured per stem (isolated renders
of melody/countermelody/harmony/bass/drums/PSG): no present stem
may be inaudible or dominate the melody. Harmony in the melody's
register loses volume; pad/strings/choir more than an octave above
drop an octave (recorded under `mix` in the audit).

### Drum translation (GM 27–87 → Mega Drive)

Fixed, musical distribution with no silent discards — every
percussion note becomes a type with a destination; same-step
conflicts follow the priority kick > snare > crash > clap > tom >
open hat > closed hat > ride > perc, with channel *fallback* when
available (crash/clap fall to noise if PCM2 is busy), all accounted
for (`bateria_por_tipo`, `bateria_fallbacks`, `descartes_bateria`).

| GM notes | Type | DualPCM | SMPS |
|---|---|---|---|
| 35–36 kick drum | kick | PCM1 (foundation, kick only) | DAC $81 |
| 38/40 snare | snare | PCM2 | DAC $82 |
| 39 clap | clap | PCM2 (noise fallback) | DAC $82 (noise fallback) |
| 41/43/45/47/48/50 toms, 60–66 bongo/conga/timbale, 78–79 cuíca, 86–87 surdo | tom | PCM2 with pitch from the note | DAC timpani $88–$8B |
| 42/44 closed/pedal hi-hat | hat_fechado | PSG noise, short envelope | PSG3 noise |
| 46 open hi-hat | hat_aberto | PSG noise, long envelope | PSG3 noise |
| 49/52/55/57 crash/china/splash | crash | PCM2 (body) or open noise | long PSG3 noise |
| 51/53/59 ride/bell | ride | medium PSG noise | PSG3 noise |
| 54/69/70/73/74/82 tambourine/cabasa/maraca/guiro/shaker, 27–30 effects | perc_noise | short PSG noise | PSG3 noise |
| 31–34/37/56/58/67/68/71/72/75–77/80/81/83–85 cowbell/agogô/claves/blocks/triangle/etc. | perc | short square PSG blip on a support channel (without stealing a harmony cell) | PSG3 noise |

Volume per type is normalized with an audible floor and respected,
reinforced velocity (saturation + tail + FM/noise layer): kick
124–127, snare 122–127, tom 120–127, hats/ride on noise 12–15 (of
15) — drums present without swallowing the melody. Kick/snare/tom
samples come from the **TheRealCounterGM** soundfont (Andrew Lima)
with gentle saturation for body; SMPS uses the Sonic 1 DAC samples.

**Drums from the MP3 guide** (default on in strict mode with
`--mp3`; turn off with `--sem-bateria-guia`): the guide is analyzed
in low envelope (<150 Hz, kick) and high/noisy envelope (>3 kHz,
snare/hat) per sixteenth note. If the MIDI already has good drums,
only their volume is reinforced by the strength detected in the
guide. If the MIDI's drums are weak/absent and the guide's are
clear, a conservative pattern is inferred from the MP3's peaks
(detected kick/snare + eighth-note hats where high energy is
continuous), marked as inferred in the audit (`bateria_guia`). The
guide also produces `alertas_presenca`: strong energy in a band
with no corresponding MIDI instrument becomes an alert — an
instrument without a source is not invented. Limit: envelope
detection in a dense mix is approximate (bass and kick blur in the
low band).

### Audit (`auditoria.json` / `auditoria-smps.json`)

Notes in/kept/discarded by reason, function and target channel;
classified channels with the why; quantization error to the
sixteenth-note grid; complete-triad rate on strong beats
before/after; BPM used and tempo events; pitch bend/pan/sustain
counted. DualPCM: MIDI vs render duration, WAV peak/RMS and onsets
read back from the `.fur`. SMPS: chosen tempo and resulting BPM,
voices, bytes per channel and **structural validation of the
`.bin`** (its own parser re-reads header/pointers/streams and checks
notes and durations per channel against the arrangement).

### Example

`exemplos/vidro-e-sol.mid` is a short original theme (melody,
harmony, bass and GM drums). Run:

```sh
python3 mid2md.py exemplos/vidro-e-sol.mid -o out
```

and compare with the already generated
`exemplos/vidro-e-sol-md.mp3` / `exemplos/vidro-e-sol-md.fur`.

### Multiplatform build

- **Zipapp** (single file, needs Python 3):
  ```sh
  mkdir -p /tmp/mid2md-zipapp && cp mid2md.py /tmp/mid2md-zipapp/__main__.py
  python3 -m zipapp /tmp/mid2md-zipapp -p '/usr/bin/env python3' -o mid2md.pyz
  ```
  This repository's `mid2md.pyz` was generated and tested this way
  on Linux (DualPCM and SMPS profiles, numbers identical to the
  script).
- **Executable without Python** (PyInstaller onefile):
  ```sh
  pip install pyinstaller
  pyinstaller packaging/mid2md.spec   # produces dist/MID2MD[.exe]
  ```
  There was no PyInstaller in this phase's development environment,
  so the local build was not run here — spec and CI are ready and
  the smoke test runs in CI. Honestly: the Windows/Mac binary was
  **not** tested locally.
- **CI** (`.github/workflows/build.yml`): a
  windows-latest/macos-latest/ubuntu-latest matrix produces
  `MID2MD-win.exe`/`MID2MD-macos`/`MID2MD-linux` as artifacts
  (manually via *workflow_dispatch* or on a `v*` tag, which also
  attaches the executables to the release), with an SMPS smoke test
  on each OS.

### Honest limits

- **FM timbre is an approximation**, not a 1:1 reproduction of the
  GM/XG instrument. Notes/rhythm/structure are faithful within the
  profile's polyphony; layers doubling the same pitch are merged.
- **Pitch bend is not applied** (counted and reported). Hard pan
  (L/center/R): in SMPS from the MIDI pan; in DualPCM from
  refinement against the guide (without guide/refinement, center).
- **Tempo changes**: uses the dominant tempo and reports events.
- **Sixteenth-note grid**: triplets/32nds are quantized to the
  nearest row (error reported).
- **SMPS not yet tested in a ROM/emulator** — validation is
  structural (own parser) against the documented specification.
  The first real test is assembling the `.asm` in a Sonic 1
  disassembly.
- **"Every modifiable game"** = coverage by driver family, not a
  universal patch (see `docs/compatibilidade.md`).
- Very long songs: DualPCM has the `.fur` format's limit of 256
  orders/patterns per channel (clear error if exceeded).
- **Vocals (`--vocal`)**: 13,750 Hz ceiling, megabyte-sized sample,
  rights belong to whoever recorded the voice (see the vocal
  section above).

### Next steps

1. Test the SMPS `.asm` assembled in a Sonic 1 disassembly
   (emulator) and adjust what the ear points out.
2. Next exporters by family: Echo (ESF), Fractal (via Furnace),
   MDSDRV (MML), GEMS — order and rationale in
   `docs/compatibilidade.md`. XGM2 is already viable today via
   `.vgm`.
3. Per-instrument timbre from the guide (stems + optimizing FM by
   each layer's spectrum); today refinement adjusts global
   brightness/volumes measured against the whole guide.
4. Pitch bend on DualPCM via Furnace effects; per-section variable
   tempo.

---

<a id="português"></a>

## Português

# MID2MD — arranja qualquer MIDI para o Mega Drive sozinho

Inspirado no MID2SMPS, mas sem exigir MIDI pré-dividido em canais:
o **MID2MD** lê um `.mid` qualquer (GM/XG), classifica cada canal por
função musical (melodia mais notável, baixo, harmonia, arpejo,
rítmica, bateria), distribui as notas pelos canais do driver alvo
seguindo as regras de distribuição estilo Master System e gera o
arquivo importável — com auditoria completa do que foi mantido,
descartado e por quê.

> Por que não "MID2SMD"? Difere uma letra do **MID2SMPS** existente
> (ferramenta do ValleyBell p/ Sonic 1, mapeamento fixo, exige MIDI
> pré-dividido em até 10 canais) e `.smd` já é o formato de ROM do
> Super Magic Drive. MID2MD diz o que faz: MIDI → Mega Drive.

Autor: **Andrew Lima**. Licença MIT (ver `LICENSE`).
Histórico de versões: [`CHANGELOG.md`](CHANGELOG.md) (atual:
v0.1.0, 28/12/2026).
> **Aviso de auxílio de IA:** o MID2MD é um projeto de Andrew
> Lima, desenvolvido com auxílio de IA (Muse). As ideias, as
> regras musicais, as decisões e o veredito final são dele; a IA
> ajudou a implementar, medir e documentar.

Exemplo original em `exemplos/` (MIDI composto para este
repositório + arranjo gerado).

### Instalação

O MID2MD roda em **Windows, macOS e Linux** com **Python 3**
(3.10 ou mais novo recomendado). O núcleo usa só a biblioteca
padrão; recursos opcionais pedem ferramentas opcionais (abaixo).

**1. Instale o Python 3**

- Windows: baixe em [python.org](https://www.python.org/downloads/)
  e marque **"Add python.exe to PATH"** na instalação.
- macOS: baixe em [python.org](https://www.python.org/downloads/)
  ou `brew install python`.
- Linux: `sudo apt install python3` (Debian/Ubuntu),
  `sudo dnf install python3` (Fedora) ou
  `sudo pacman -S python` (Arch).

Confira: `python3 --version` (no Windows, `python --version`).

**2. Baixe o MID2MD**

```sh
git clone https://github.com/AndrewLimaOS/mid2md.git
cd mid2md
```

Sem Git? Use o botão verde **Code → Download ZIP** no GitHub e
descompacte onde quiser.

**3. Rode**

Mais fácil: arraste um `.mid` (ou `.mod`, ou áudio) para o lançador
do seu sistema — `MID2MD.bat` (Windows), `MID2MD.command` (macOS)
ou `mid2md.sh` (Linux). Ele cria uma pasta `musica-mid2md` ao lado
do arquivo com o arranjo. No macOS/Linux, se o lançador não rodar,
torne executável uma vez: `chmod +x mid2md.sh`.

Pelo terminal:

```sh
python3 mid2md.py musica.mid -o pasta_saida
# zipapp de arquivo único, mesmas opções:
python3 mid2md.pyz musica.mid -o pasta_saida
```

Primeiro teste com o exemplo original incluído:

```sh
python3 mid2md.py exemplos/vidro-e-sol.mid -o teste
```

**4. Ferramentas opcionais, por recurso**

- **ffmpeg** — guia de áudio em `.flac`/`.wav`/`.ogg`/`.m4a` e
  exports `.mp3`/`.flac`: [ffmpeg.org](https://ffmpeg.org/download.html),
  ou `winget install ffmpeg` / `brew install ffmpeg` /
  `sudo apt install ffmpeg`.
- **Furnace Tracker** — renderiza `.vgm`/`.vgz`/`.wav` do `.fur`
  gerado: [github.com/tildearrow/furnace](https://github.com/tildearrow/furnace).
  Sem ele, o `.fur` editável sai do mesmo jeito.
- **Áudio sem MIDI** (transcrição): `pip install -r requirements-mp3.txt`
- **Stems e vocal** (separação Demucs / Mel-Band Roformer):
  `pip install -r requirements-vocal.txt` — o modelo vocal tem
  ~913 MB e a separação em CPU é lenta (minutos por música); é
  opcional e só entra com `--vocal` ou transcrição por stems.

**Problemas comuns**

- "python não é reconhecido" (Windows): reinstale o Python com
  **"Add python.exe to PATH"** marcado, ou use o lançador `py`:
  `py mid2md.py musica.mid`.
- macOS bloqueia o lançador: clique com botão direito → Abrir, uma vez.
- Sem exports de áudio: instale ffmpeg e Furnace (acima); o `.fur`
  e a auditoria sempre são gerados.

### Filosofia: arranjador que ouve e decide, não misturador

> O MID2MD não pode só misturar um MIDI com outro: ele tem que
> ouvir a música original e decidir, como um arranjador.

O MID2MD **ouve o guia e julga**: mede cada fonte contra o MP3
(croma harmônico + envelope de onsets), **seleciona** uma fonte
principal única para melodia+baixo+harmonia, **rejeita** fonte ou
trilha incompatível (registrando o porquê), **alinha** tom, offset
e andamento, e **filtra** nota de harmonia que choca com o acorde
em tempo forte. Mistura cega de MIDIs nunca é o padrão: com
`--mp3`, esse julgamento (modo estrito) é o comportamento padrão;
sem MP3, unir harmonia de outra fonte também exige prova de
compatibilidade harmônica. A parte de IA é a **transcrição**
(Basic Pitch, quando a entrada é áudio) somada ao **julgamento
musical por análise** (croma/onsets/harmonia). Não é IA generativa
e não promete timbre 1:1 — promete decisão musical medida e
auditável, com o que foi rejeitado sempre visível.

### Como usar

```sh
# Perfil DualPCM (Furnace): .fur editável + exports de áudio/VGM
python3 mid2md.py <entrada.mid> -o <dir_saida>

# Perfil PCM mono clássico (YM2612 canal 6 = 1 DAC, sem DualPCM)
python3 mid2md.py <entrada.mid> -o <dir_saida> --driver pcm

# Perfil SMPS (Sonic 1): .bin + .asm SMPS2ASM p/ disassembly
python3 mid2md.py <entrada.mid> -o <dir_saida> --driver smps
python3 mid2md.py <entrada.mid> -o <dir_saida> --driver smps --loop

# MIDI + áudio-guia: modo estrito + REFINAMENTO contra o guia são
# o PADRÃO (fonte principal provada, rejeições, filtro harmônico,
# estrutura/dinâmica/bateria/timbre/pan/eco medidos contra o
# guia); --sem-refinar desliga o refinamento; --sem-estrito volta
# à mistura livre (não recomendado). O guia pode ser
# .mp3/.flac/.wav/.ogg/.m4a (decodificado via ffmpeg); --guia é
# alias de --mp3, ex.: --guia <guia.flac>
python3 mid2md.py <entrada.mid> --mp3 <guia.mp3> -o <dir_saida>
python3 mid2md.py <entrada.mid> --guia <guia.flac> -o <dir_saida>
python3 mid2md.py <entrada.mid> --mp3 <guia.mp3> --sem-refinar -o <dir_saida>

# Vários MIDIs da mesma música (seleção dos melhores instrumentos)
python3 mid2md.py a.mid b.mid c.mid -o <dir_saida>
python3 mid2md.py a.mid --midi b.mid --mp3 guia.mp3 -o <dir_saida>

# MP3/áudio sem MIDI: stems (vocal/baixo/bateria/resto) + transcrição
# por papel são o PADRÃO quando o separador está instalado
python3 mid2md.py <entrada.mp3> -o <dir_saida>
python3 mid2md.py <entrada.mp3> --sem-separar -o <dir_saida>  # mix inteira
python3 mid2md.py <entrada.mp3> --vocal -o <dir_saida>  # + voz no PCM2
```

Windows/Mac/Linux: o núcleo (arranjo + `.fur`/`.bin`/`.asm` +
auditoria) é Python 3 só com biblioteca padrão — sem pip, sem
Furnace, sem ffmpeg. Formas de rodar:

| Forma | Como |
|---|---|
| Script | `python3 mid2md.py ...` (Windows: `py mid2md.py ...`) |
| Arquivo único | `python3 mid2md.pyz ...` (zipapp, testado no Linux) |
| Executável | `MID2MD-win.exe` / `MID2MD-macos` / `MID2MD-linux` (PyInstaller, via CI — ver abaixo) |

Exports de áudio/VGM (perfil DualPCM) são **opcionais**: se o Furnace
Tracker estiver instalado, a CLI o encontra (PATH, locais comuns de
cada SO, `--furnace <caminho>` ou `$FURNACE_BIN`) e gera
`.wav`/`.vgm`/`.vgz`; `.mp3` e `.flac` (lossless, mesma duração)
saem do WAV via ffmpeg (`--ffmpeg`/`$FFMPEG_BIN`), nos dois perfis
(no SMPS o render é um preview audível via Furnace, arquivo
`<nome>-smps-preview.fur`; o arquivo de jogo continua `.bin`/`.asm`).
Sem eles, o `.fur` e a auditoria são gerados do mesmo jeito e o aviso
diz exatamente o que faltou. `--sem-exports` pula essa etapa.

#### Saídas por perfil

**DualPCM** (11 canais: FM1–FM5 + PCM1/2 no canal 6 do YM2612,
PSG1–PSG3 + noise do SN76489):

| Arquivo | O que é |
|---|---|
| `<nome>-md.fur` | módulo Furnace editável (formato-mestre) |
| `<nome>-md.vgm` / `.vgz` | VGM em *direct stream* (necessário p/ DualPCM); também serve p/ XGM2/SGDK |
| `<nome>-md.wav` / `.mp3` / `.flac` | render completo (FLAC lossless) |
| `<nome>-md-amostra60.mp3` | primeiros até 60 s p/ ouvir rápido |
| `auditoria.json` | auditoria completa do arranjo |

**PCM mono** (10 canais: FM1–FM5 + 1 DAC no canal 6 do YM2612,
PSG1–PSG3 + noise): mesmas saídas do DualPCM (`.fur`/`.vgm`/áudio),
para jogos/drivers sem DualPCM. Um PCM só significa kick/snare/
tom/crash disputando o mesmo canal por prioridade
(kick > snare > crash > clap > tom); hats/ride continuam no noise.
O que se perde vs DualPCM é medido na auditoria (conflitos de
bateria no mesmo passo).

**SMPS** (formato Sonic 1: 5 FM + 1 DAC + PSG1/2 + PSG3 noise):

| Arquivo | O que é |
|---|---|
| `<nome>-smps.bin` | música SMPS binária (ponteiros relativos ao início, vozes FM embutidas) |
| `<nome>-smps.asm` | mesmo arranjo em SMPS2ASM editável p/ disassembly Sonic 1/2/3K e Flamedriver |
| `auditoria-smps.json` | auditoria + validação estrutural do `.bin` |
| `<nome>-smps.wav` / `.mp3` / `.flac` | preview audível do arranjo SMPS (render Furnace) |

Opções: `--titulo "..."`, `--amostra-seg N`, `--sem-exports`,
`--driver dualpcm|pcm|smps`, `--loop` (SMPS: loop infinito; padrão para
no fim), `--mp3 <guia>`, `--mp3-mix`, `--estrito-mp3` (explícito;
já é o padrão com `--mp3`), `--sem-estrito` (mistura livre, não
recomendado), `--refinar` (explícito; já é o padrão no estrito com
`--mp3`), `--sem-refinar`, `--sem-preencher`, `--sem-reforco-pcm`,
`--separar`, `--vocal` (opcional, ver abaixo), `--vocal-modelo`,
`--vocal-limiar`, `--vocal-stem`, `--furnace <caminho>`,
`--ffmpeg <caminho>`.

#### Todos os canais trabalhando (preenchimento musical)

Nenhum canal melódico fica parado havendo material: além do
transbordo natural da harmonia p/ os PSG, o preenchimento (padrão
nos perfis dualpcm/pcm, `--sem-preencher` desliga) ocupa só os
vãos, sem roubar canal nem sacrificar melodia/baixo e sem inventar
nota fora do acorde vigente da fonte:

| Canal | Papel |
|---|---|
| FM1 | melodia |
| FM2–FM4 | contramelodia/harmonia/ritmica (acorde dividido em vozes reais: terça num FM, quinta noutro; pan duro L/R na harmonia) |
| FM5 | baixo |
| PCM1 / PCM mono | kick (fundação) |
| PCM2 | snare/tom/crash/clap |
| PSG1 | arpejo da tríade vigente (raiz/terça/quinta, lição Master System) nos vãos |
| PSG2 | dobra/eco da melodia em oitava, volume baixo |
| PSG3 | dobra quadrada do baixo (corpo) quando o guia é pesado no grave ou o PSG3 está ocioso; percussão latina |
| Noise | hats/ride/crash de apoio |

A auditoria traz `canais_alvo.ocupacao_antes_pct` /
`ocupacao_depois_pct` (% de passos ativos por canal) e as notas
criadas por tipo. Bateria PCM tem reforço de volume/corpo por
padrão (saturação + cauda de sustain nos samples, coluna no teto,
camada FM de sine-drop no kick e noise curto no snare quando há
canal livre no passo; `--sem-reforco-pcm` volta ao comportamento
anterior) — bateria que existe no papel mas não se ouve na mix é
defeito, não estilo.

### Como usar MP3

**Junto do MIDI (guia):** o MP3 é a referência que o arranjo tem
que seguir — e o **modo estrito é o padrão** sempre que há `--mp3`
(a flag `--estrito-mp3` existe como forma explícita; `--sem-estrito`
desliga e volta à mistura livre, **não recomendado**). No modo
estrito, cada fonte é medida contra o guia (croma por quadro de
0,5 s com busca de offset −10..+10 s, transposição −6..+6 semitons
e escala de tempo; correlação de onsets; tom estimado; dissonância
interna). Uma **única fonte principal** fornece
melodia+baixo+harmonia; outra fonte só entra para função que falta
na principal **e** com prova harmônica (croma contra o MP3 e choque
em tempo forte sem piorar); **união de harmonia de fontes
diferentes é proibida**. Offset/transposição/escala só são
aplicados com ganho medido. Depois da alocação, um **filtro de
encaixe harmônico** move ou remove nota de
harmonia/contramelodia/rítmica em tempo forte que choca (semitom/
trítono contra fundamental/terça) — melodia e baixo nunca são
alterados. Diagnóstico por fonte, rejeições com motivo e
dissonância antes/depois ficam em `fontes.json`/`auditoria.json` e
são impressos no terminal: o julgamento é visível, não só o
resultado. Se nenhuma fonte combinar bem com o MP3 (croma baixo),
o programa diz isso — provavelmente o MP3 é outra versão/arranjo,
e seguir à risca exige transcrever o MP3 e usar a transcrição
como fonte principal.

```sh
python3 mid2md.py musica.mid --mp3 guia.mp3 -o saida             # estrito + refinamento (padrão)
python3 mid2md.py musica.mid --mp3 guia.mp3 --sem-refinar -o saida
```

Gera também `guia-mp3.json` com duração do guia vs MIDI (avisa se
divergir >2 s ou >3%), loudness RMS por compasso e por seção de 4
compassos, centroide espectral (brilho) e energia grave/aguda.
Guia pode ser `.mp3` ou `.wav` (`.wav` dispensa ffmpeg; MP3 usa o
ffmpeg p/ decodificar). Nos lançadores, arraste o `.mid` e o `.mp3`
juntos.

#### Refinamento contra o guia (padrão no modo estrito)

Depois de escolher a fonte e filtrar os choques, o MID2MD faz um
**ciclo de refinamento guiado por medição** contra o MP3 base
(`--refinar` é a forma explícita; `--sem-refinar` desliga e volta
ao comportamento anterior). Cada passo registra antes/depois em
`auditoria.json`/`guia-mp3.json` (chave `refinamento`) e no
terminal:

1. **Estrutura/duração** — alinhamento DTW de croma por compasso
   entre guia e fonte. Trecho do guia sem correspondente só vira
   **repetição de seção do MIDI** com similaridade de croma
   ≥ 0,82 e dinâmica compatível (em empate de loop, repete a
   ocorrência mais recente). Outro/aplausos/ambiente no fim da
   gravação são identificados (energia aguda alta, dinâmica
   caindo) e **não são inventados** — a duração da fonte é
   mantida e o relatório diz o que é o material extra.
2. **Dinâmica e expressão por nota** — fator de compasso do guia
   (RMS vs mediana, suavizado, 0,7–1,15) multiplicado pela
   loudness do guia no onset de cada nota de melodia/baixo
   (expoente 0,25, limitado 0,88–1,10; melodia com piso
   audível). Intro suave e refrão forte seguem o guia sem
   achatar. Com refinamento, `--mp3-mix` não é aplicado de novo.
3. **Bateria contra o guia** — onsets de kick (grave) e snare
   (agudo) detectados no guia são comparados aos hits do
   arranjo (tolerância ±1 passo, precisão/recall registrados).
   Hit forte do guia que falta é adicionado na grade (só fluxo
   ≥ p80, teto de 15% do existente); hit do arranjo em compasso
   onde o guia está sem bateria **e quieto** (intro ou muito
   abaixo da mediana) é rebaixado ×0,7. Limiares conservadores:
   detecção fraca no meio da música não apaga bateria boa.
4. **Timbre/brilho iterativo** (DualPCM com exports) — renderiza
   um trecho de até ~120 s no Furnace, mede centroide espectral
   e energia por bandas (grave/médio/agudo) por compasso do
   render vs guia, ajusta parâmetros globais seguros (TL dos
   moduladores FM = brilho, feedback, volume PSG/noise/baixo/
   harmonia; melodia só baixa 1–2 colunas contra clipping) e
   re-renderiza até 3 vezes, ficando com o **melhor medido**
   (distância espectral + penalidade de pico). Se não melhorar,
   volta ao ajuste base. No SMPS, estrutura/dinâmica/bateria
   valem para o `.bin`/`.asm` e pan/eco aparecem no preview.
5. **Espaço/estéreo do hardware** — largura e balanço L/R do
   guia (inclusive por banda) decidem o **pan duro** da
   harmonia/contramelodia/arpejo/rítmica nos canais FM (efeito
   `80xx`: `00` esquerda, `FF` direita), respeitando o pan MIDI
   da fonte nos extremos; melodia/baixo/bateria ficam no centro
   e o PSG do Mega Drive é mono. Se a cauda do guia for
   reverberante (guia estéreo com cauda medida ≥ 0,40), entra
   um **eco PSG curto e baixo** (~0,35 s, volume 8/15) atrás da
   melodia, só em canal de apoio livre.

Limite honesto: "mais perfeita ao MP3" = mais perto **medido** em
estrutura, dinâmica, bateria e brilho. O timbre FM continua
aproximação do instrumento gravado e, sem `--vocal` (abaixo), o
vocal da gravação vira melodia FM, não voz. Sem Furnace, os passos 1–3 e 5 rodam mesmo
assim; só a iteração de timbre é pulada e registrada.

#### Vocais no DualPCM (opcional: `--vocal`)

Com `--vocal`, a voz do guia é separada com **Mel-Band Roformer**
(`vocals_mel_band_roformer.ckpt` via
[audio-separator](https://github.com/nomadkaraoke/python-audio-separator)/UVR)
e toca **de verdade no PCM2** do DualPCM, a 13.750 Hz, em chunks
por compasso alinhados à grade e ao offset do modo estrito:

```sh
python3 mid2md.py musica.mid --mp3 guia.mp3 --vocal -o saida
# ajustes opcionais:
python3 mid2md.py musica.mid --mp3 guia.mp3 --vocal \
    --vocal-limiar 0.3 --vocal-modelo outro_modelo.ckpt -o saida
# já tem a voz separada? dispensa o Roformer:
python3 mid2md.py musica.mid --mp3 guia.mp3 \
    --vocal-stem voz.wav -o saida
```

Regras do arranjo com vocal:

- **Substituição**: onde há voz, só a voz faz o papel solista —
  melodia FM, contramelodia, harmonia aguda de família solista
  (sax/reed/brass/cordas solo) e dobra/eco PSG da melodia saem de
  cena, sem dobrar nem alternar com a frase. Nos trechos
  instrumentais, a melodia FM volta.
- **Bateria**: kick continua no **PCM1**; snare/tom/crash/clap
  migram do PCM2 para o **noise** nos compassos com voz (vencendo
  hat/ride no mesmo passo) e voltam ao PCM2 onde não há voz.
- **Mapa vocal por compasso**: compasso conta como "com vocal"
  se o RMS da voz separada for ≥ `--vocal-limiar` (padrão 0,35)
  do compasso mais forte, com piso absoluto contra ruído. Mapa,
  remoções, migrações e tamanhos ficam em `auditoria.json`
  (chave `vocal`) e no terminal.
- **Mix**: a banda é rebaixada um pouco (FM/PSG/noise/bateria)
  para a voz sentar na frente; a voz passa por compressão suave
  e saturação para inteligibilidade no PCM.
- Só no perfil **DualPCM**, com `--mp3` guia ou com áudio
  sozinho (voz da separação de stems). No PCM mono a
  voz tomaria o único PCM e a bateria inteira cairia para o
  noise; no SMPS não há sample de voz — nesses perfis o programa
  para com erro claro. **Desligado por padrão**: sem `--vocal`, o
  resultado é bit a bit o mesmo de antes.

Requisitos: `pip install -r requirements-vocal.txt`
(`audio-separator[cpu]`; pesado, traz PyTorch e baixa o modelo de
~913 MB na primeira execução). Em CPU a separação leva **minutos
por música**; o stem fica em **cache por hash do guia + modelo**
(`~/.cache/mid2md/vocal/`, ou `$MID2MD_VOCAL_CACHE`) e rodar de
novo a mesma música não separa outra vez. Sem o separador
instalado, o programa para com o comando exato de instalação, sem
gerar arquivo falso.

Limites honestos: 13.750 Hz é o teto do DualPCM — o corpo da voz
fica, o brilho e a sibilância acima de ~6,9 kHz são cortados
(lo-fi de chip, reconhecível e com charme, não é a gravação). O
sample vocal da música inteira tem **megabytes**: cabe em
`.vgm`/demonstração, não numa ROM de época; para jogo, o caminho
é frase curta cantada. E os **direitos da voz extraída são de
quem a gravou** — uso privado/estudo; publicar é decisão e risco
de quem publica.

**Sem MIDI (transcrição com stems):** passe o áudio como entrada.
Com o separador instalado, o padrão é separar os stems
(vocal/baixo/bateria/resto) e transcrever **cada papel no seu
lugar**; sem separador, cai p/ a mix inteira com aviso declarado
(`--separar` explícito exige o separador e para com a instrução de
instalação; `--sem-separar` força a mix).

```sh
python3 mid2md.py musica.mp3 -o saida            # stems (padrão) + arranjo
python3 mid2md.py musica.mp3 --sem-separar -o saida  # mix inteira
python3 mid2md.py musica.mp3 --vocal -o saida    # + voz de verdade no PCM2
```

Quem transcreve é o **Basic Pitch** (Spotify), que precisa estar
instalado — o MID2MD detecta o executável/módulo (inclusive um
`.venv-mp3` ao lado do programa) e, se não achar, para com o comando
exato de instalação, sem gerar arquivo falso:

```sh
# Windows
py -m pip install "basic-pitch[onnx]"
# Mac/Linux
python3 -m pip install 'basic-pitch[onnx]'
```

A variante `[onnx]` evita o TensorFlow pesado; recomendado Python
3.10/3.11. Também dá p/ usar `pip install -r requirements-mp3.txt`.
Os stems vêm do **Demucs htdemucs** via audio-separator (o mesmo
instalador do `--vocal`; executável `demucs` clássico também é
detectado; `--separar-modelo htdemucs_ft.yaml` é mais preciso e
mais lento, `htdemucs_6s.yaml` separa também guitarra e piano).
A separação fica em **cache por hash do áudio**. Cada papel é
transcrito no seu lugar: **vocal → melodia**, **baixo → linha de
baixo** grave e monofônica, **resto → harmonia** (sem dobrar
melodia/baixo nota a nota) e **bateria → onsets detectados do
stem** por banda (grave = kick, médio/agudo = snare, agudo fraco
= hat; sem Basic Pitch). O andamento é **estimado do stem de
bateria** p/ a grade cair no tempo (`--bpm` manda). Com `--vocal`
junto, a voz do stem vocal toca no PCM2 substituindo a melodia
FM onde canta. A saída guarda **`transcrito.mid`** p/ você revisar
e corrigir antes de confiar no arranjo: é rascunho, nunca 1:1.

Medido num trecho de refrão de louvor (31 s, só pelo MP3, contra o
MIDI de referência da mesma música; melodia comparada na oitava
da voz): **com stems** melodia precisão 30,7%/recall 47,7%, baixo
21,6%/35,5%, snare 75%/100%, kick 24,4%/76%, BPM estimado exato
(62,0); **sem stems** (mix) melodia 7,4%/35,4%, baixo
2,6%/25,8% e bateria zero. Limites: hat pedal/ride do stem
costumam virar kick (vazamento grave), a harmonia transcrita do
stem "resto" é a parte mais fraca (tríade completa ~37% nos dois
modos nesse trecho) e nota fantasma/erro de oitava acontecem.
Na mix (render de volta p/ MIDI): precisão 61,8%, recall 35,8%.
Nos lançadores, arraste só o `.mp3`/`.wav`.

Para importar em jogos modificáveis, veja
[`docs/compatibilidade.md`](docs/compatibilidade.md): a cobertura é
por **família de driver** (SMPS, GEMS, Echo, Fractal, MDSDRV, XGM2,
Furnace/DefleMask, VGM) — não existe patch universal, porque a
inserção numa ROM específica depende do disassembly/espaço daquele
jogo. O MID2MD gera o arquivo importável de cada família + o guia.

#### Patches personalizados: SysEx DX7 e instrumentos ripados (`--patch`)

Traga o seu timbre em vez do patch interno da família — bancos
SysEx de DX7, instrumentos ripados de jogos de Mega Drive ou
patches dos seus próprios synths:

```bash
# patch na melodia (seletor por nome ou número dentro do banco)
python3 mid2md.py musica.mid --patch banco.syx:"E.PIANO 1" -o saida
# troca uma família/função
python3 mid2md.py musica.mid \
  --patch-familia piano=banco.syx:"E.PIANO 1" \
  --patch-familia cordas_ensemble=banco.syx:"STRINGS 1" \
  --patch-familia baixo=ripado.tfi -o saida
# pasta pessoal: arquivos nomeados pela família/função
# (piano.syx, melodia.tfi, baixo.opm, coro.fui...)
python3 mid2md.py musica.mid --patches meus-patches/ -o saida
```

Formatos suportados: **`.syx`** Yamaha DX7 (banco VMEM de 32
vozes e voz única VCED), **`.fui`** Furnace FM, **`.opm`**
VOPM/YM2151, **`.tfi`** TFM Music Maker, **`.dmp`** preset
Genesis do DefleMask. GenMDM SysEx e `.wopn`/`.vgi`/`.y12`
ainda não. A auditoria (`patches_personalizados`) registra qual
patch foi para qual família/função, o arquivo de origem e a nota
de conversão; o instrumento mantém o nome do patch no `.fur`.
Sem pedido de patch, a saída é bit a bit idêntica à de antes.

**A conversão DX7 é tradução, não identidade.** O DX7 tem 6
operadores; o YM2612 tem 4. O MID2MD preserva **pares
modulador→carrier** — é no par que mora o caráter FM (o tine de
14× do E.PIANO 1 é o par OP2→OP1) — pontuando cada par por
nível do carrier e caráter do modulador (razão alta e envelope
de ataque que decai valem mais que nível sozinho). Dois pares
viram YM alg 4, um par + dois carriers alg 6, cadeia/
ramificação de um carrier alg 0/2 e aditivo alg 7. Níveis de
modulador e feedback são reescalados para o YM2612 (a escala
dele satura bem antes da do DX7) e o envelope de 4 estágios é
mapeado para AR/DR/D2R/SL/RR preservando sustain alto e
decaimento gradual. LFO, pitch EG e level scaling não têm
equivalente e são descartados. O resultado mantém o caráter do
patch, mas é uma leitura de 4 operadores de uma voz de 6: um
terceiro par desafinado, por exemplo, não cabe.

Onde conseguir patches legalmente: dumps dos seus synths, bancos
comprados ou compartilhados livremente (por exemplo os bancos
VRC do DX7 em yamahablackboxes.com, VRC101–VRC112) e
instrumentos ripados dos seus jogos/ferramentas (Furnace/
DefleMask exportam `.fui`/`.dmp`). Este repositório não inclui
patch de terceiros.

### Sample de programa (`--sample-programa`)

`--sample-programa 55=Impact_Hit.sf2` toca um sample de verdade
(preset SF2 daquele programa, ou um .wav) no PCM nas notas
daquele programa GM, no lugar do patch FM — ex.: seu Impact Hit
onde o MIDI tem Orchestral Hit. Tem prioridade no PCM, o canal
fica reservado por 4 passos p/ a bateria não cortar a cauda, e
raiz/afinação/atenuação do SF2 são respeitadas. Canal de
guitarra que vira solo num trecho também é promovido a
contramelodia FM com patch de guitarra, nunca fica como PSG
quietinho: dobra FM na mesma altura e uma oitava acima no volume
máximo, dobra PSG uma oitava acima e ducking forte do
acompanhamento (o piso de volume da guitarra base cai junto com
o ducking, p/ não mascarar o solo com o mesmo timbre).

### Tracker .mod: tradutor sample -> instrumento (`--mod-sample`)

```sh
# .mod ProTracker (4 canais M.K. e variantes 6/8 canais): os
# samples são traduzidos um a um (ver abaixo)
python3 mid2md.py musica.mod -o saida
python3 mid2md.py musica.mod --mod-sample pcm -o saida  # força PCM
python3 mid2md.py musica.mod --mod-sample fm -o saida   # força FM
```

Tracker não tem instrumento GM, tem **samples** — então o MID2MD
tem um **tradutor sample -> instrumento**: analisa cada sample
(nome, duração, loop, envelope, espectro, ruído x tom) e decide,
com o motivo registrado na auditoria (`mod.decisoes`):

| Sample | Decisão (`auto`) | Por quê |
|---|---|---|
| bateria pelo nome ou percussivo/ruidoso curto | **PCM/noise de bateria** | kick no PCM1, snare no PCM2, hat/ride no noise — sample de verdade a 13.750 Hz |
| one-shot melódico curto (< 0,4 s, sem loop) | **PCM** | o sample de verdade preserva o ataque (orçamento: 2 canais, bateria tem prioridade) |
| melódico sustentado com loop | **patch FM aproximado** | análise espectral (fundamental, harmônicos, envelope) gera FM 4-op que imita o caráter |
| onda quadrada em loop | **PSG** | quadrada do SN76489 é a tradução natural |
| sample longo sem loop | **FM aproximado** | PCM inteiro estouraria orçamento/memória |

`--mod-sample pcm|fm` força o caminho (percussão continua na
bateria). Efeitos de tracker: volume (Cxx/Axx), speed/tempo (Fxx),
position jump (Bxx), pattern break (Dxx), note cut/delay (ECx/EDx),
sample offset (9xx) e portamento/slide aproximados no pitch são
aplicados; arpejo (0xx), vibrato (4xx/6xx), tremolo (7xx) e pan
(8xx) não traduzem p/ a grade de semicolcheia — são contados na
auditoria, não fingidos. Limites honestos: patch FM de sample
**não é clonagem** (formante/ruído não vira FM); sample PCM longo
é truncado em 1,2 s (declarado); direitos dos samples são de quem
fez o .mod, e o arranjo carrega os samples PCM decididos.
XM/IT/S3M ficam como próximo passo. Um módulo de exemplo original
está em `exemplos/vidro-e-sol.mod`.

**Calibração de afinação do sample:** sample .mod não declara nota
base — o período do tracker só define a razão de reprodução, e
cada sample foi gravado/sintetizado numa afinação própria, então
instrumentos podem soar semitons/oitavas longe da nota escrita,
cada um num tom. O tradutor mede a fundamental real de cada
sample melódico na taxa base (soma harmônica do espectro +
autocorrelação, finetune incluído) e desloca as notas pelos
semitons inteiros medidos (resíduo em cents registrado em
`mod.decisoes[].afinacao`); o PCM melódico recebe a nota base
corrigida, e a bateria PCM reproduz na razão do período escrito
(bumbo escrito em C-3 toca no dobro da taxa, como no tracker).
Sample ruidoso sem fundamental confiável mantém a nota escrita,
declarado na auditoria.

### Vários MIDIs da mesma música

Passe dois ou mais `.mid` (posicionais ou repetindo `--midi`).
**Com `--mp3`, vale o modo estrito** (acima): uma fonte principal
provada contra o guia e rejeições registradas — nada de misturar
harmonia de todo mundo. **Sem MP3**, vale a seleção por pontuação
com prova harmônica: cada trilha de cada fonte é
classificada por função e pontuada por notabilidade, completude
(duração coberta), densidade saudável, velocity e **consenso**
(nota que aparece em 2+ fontes vale mais). Com `--mp3 guia.mp3`, a
pontuação ganha correlação dos onsets da trilha com a dinâmica do
guia por compasso e compatibilidade de registro com o brilho do
guia — o MP3 ajuda a escolher a fonte mais parecida com o original.

Alinhamento automático: grade comum no BPM do primeiro MIDI (ou
`--bpm N`), offset inicial pelo primeiro onset e transposição
detectada por histograma de classes de pitch (fonte em outro tom é
transposta p/ o tom de referência; confiança registrada). Melodia,
baixo, contramelodia e rítmica vêm de **uma fonte só** (fraseado
intacto, sem Frankenstein nota a nota); harmonia de outra fonte só
une com **prova de compatibilidade harmônica** contra a referência
(choque em tempo forte não pode piorar mais de 2 pontos; rejeição
registrada em `fontes.json`), com dedupe exato, e a bateria une
com dedupe (kick/snare vencem conflito no alocador). Tudo fica em
`fontes.json`: de qual arquivo veio cada função, pontuação de todos
os candidatos e por que o vencedor ganhou.

Limites: fontes com andamento/estrutura muito diferentes alinham
mal (confira offset/confiança/duração em `fontes.json`); o guia MP3
ajuda a escolher, não garante timbre 1:1. Nos lançadores, arraste
vários arquivos de uma vez (`.mid`s e, se quiser, um `.mp3` guia).

### Arquitetura em camadas

1. **Parser MIDI próprio** — formatos 0/1, *running status*, note
   on/off, program change + bancos (GM/XG), CC7 volume, CC11
   expressão, CC10 pan, CC64 sustain (nota segurada até soltar o
   pedal), pitch bend (contado/reportado), mapa de tempo, compasso,
   nomes de trilha, SysEx (contado).
2. **Análise musical** — cada canal MIDI é classificado por função:
   melodia (maior "notabilidade": registro, velocity, monofonia,
   família do programa, densidade, dica no nome da trilha), baixo,
   contramelodia, harmonia, arpejo, rítmica, bateria (canal 10 ou
   banco de bateria XG).
3. **Alocador de vozes por perfil de driver** — regras estilo
   Master System, genéricas p/ qualquer perfil (`PERFIS` no código):
   - função fixa por canal (ex. DualPCM: FM1 melodia, FM2
     contramelodia/harmonia, FM3 harmonia, FM4 harmonia/rítmica,
     FM5 baixo, PCM1 kick, PCM2 snare/tom, PSG1–3 transbordo/eco,
     noise hi-hat; SMPS: idem com 1 DAC e PSG3 noise);
   - decisão estável por seção de 4 compassos: a mesma voz do acorde
     volta para o mesmo canal alvo — acorde nunca é cortado no meio
     da seção (lição do Synth Brass);
   - prioridade por nota: melodia > fundamental do baixo > terça >
     quinta > contramelodia > harmonia > rítmica > arpejo; o papel
     no acorde (terça/quinta/raiz/extensão) entra na conta;
   - *voice-stealing* só de prioridade menor, nunca de melodia/baixo;
   - duplicação exata já soando é descartada; nota excedente dobra
     no PSG (com transposição de oitava se fora da faixa útil do
     SN76489) ou é descartada — **tudo contabilizado** na auditoria.
4. **Timbres** — programa GM/XG → família/subfamília → patch FM de
   4 operadores (tabela completa abaixo). Base reaproveitada dos
   patches FM validados em render, com subfamílias próprias
   (violão, cravo, órgão Hammond × igreja, cordas solo × ensemble,
   coro, baixo acústico × elétrico, trompete, sax, clarinete…).
   Melodia de guitarra dist usa o patch *lead* (presença sobre a
   base). **Volume**: a coluna de volume do Furnace é exponencial
   (~0,75 dB/unidade no FM/PCM, ~2 dB no PSG, medido renderizando
   notas isoladas) — cada função tem uma base alta (melodia 124,
   baixo 121, harmonia 108…) e a velocity/CC só modulam em volta
   dela, com piso audível. Mapear velocity linear p/ 18–127 jogava
   bateria e nota suave 10–40 dB abaixo do teto (foi o sumiço da
   bateria sumindo na mix: kick pico −21 dBFS, noise RMS −70 dBFS
   contra −18,6 dBFS do render completo).
5. **Escritores por driver**:
   - `.fur` escritor validado renderizando no Furnace:
     formato v219, chips `0xBE` (YM2612 DualPCM) + `0x03`
     (SN76489), patterns de 64 linhas com deduplicação, linha =
     semicolcheia. Calibração medida no Furnace 0.6.8.3: com
     *virtual tempo* 150/150, o `ticks per second` precisa do dobro
     da fórmula ingênua, senão o render sai com metade do andamento.
   - SMPS Sonic 1 conforme a documentação pública da cena
     (SMPS2ASM do Flamewing): header com contagem FM (6, inclui
     DAC)/PSG (3), tempo divider + principal escolhidos p/ casar o
     BPM (frames/unidade = divider × main/(main−1) a 60 Hz), vozes
     FM de 25 bytes embutidas (ordem de operadores do driver S1),
     DAC `$81` kick/`$82` snare/`$83`+`$88`–`$8B` timpani, PSG3
     noise (`F3`), pan duro por canal FM a partir do pan MIDI,
     volume por nota via `E6`/`EC`, modulação básica se a fonte da
     melodia usa CC1, loop opcional via `F6`. O `.asm` sai das
     mesmas notas (macros SMPS2ASM), pronto p/ montar com
     `SonicDriverVer` 1/2/3/5 conforme o jogo/driver alvo.

### Tradução de instrumentos (GM/XG → Mega Drive)

Nenhum instrumento cai em patch genérico errado nem some sem
registro: a auditoria traz `instrumentos_traducao` (programa, nome
GM, família, patch, função, canal de destino, notas
entrada/mantidas) e `alocacao.bateria_traducao` (nota GM de
percussão → tipo). As 16 famílias GM:

| Programas GM | Família | Patch FM |
|---|---|---|
| 0–3 piano | piano | FM piano (ataque rápido, decay de piano) |
| 4–5 e-piano | epiano | FM epiano |
| 6 cravo / 7 clavinet | cravo / clav | FM cravo / clav (curto, brilhante) |
| 8–15 percussão cromática | celesta/sino/marimba/harpa | FM celesta, sino, marimba, harpa |
| 16–18 órgão Hammond/rock | orgao_hammond | FM órgão aditivo (alg. 7) |
| 19–20 órgão igreja/palheta | orgao_igreja | FM órgão suave, ataque lento |
| 21–23 acordeão/harmônica | acordeao | FM acordeão |
| 24–25 violão nylon/aço | violao | FM violão |
| 26–27 guitarra jazz/limpa | guitarra_limpa | FM guitarra limpa |
| 28 muted / 29–31 dist | muted / dist | FM muted / dist |
| 32 baixo acústico | baixo_acustico | FM baixo acústico (corpo, pouco brilho) |
| 33–37 baixo elétrico/slap | baixo_eletrico | FM baixo elétrico (pick) |
| 38–39 baixo synth | baixo_synth | FM baixo synth |
| 40–44 cordas solo | cordas_solo | FM cordas solo |
| 45 pizzicato / 46 harpa / 47 tímpanos | pizzicato/harpa/percussivo | FM próprios |
| 48–51 cordas ensemble/synth | cordas_ensemble | FM ensemble (ataque lento, atrás) |
| 52–54 coro/voz | coro | FM coro |
| 55 orquestra hit, 61–63 metais | brass | FM brass |
| 56/59 trompete, 57/58/60 trombone/tuba | trompete/trombone | FM próprios |
| 64–67 sax, 68–70 oboé/fagote, 71 clarinete | sax/reed/clarinete | FM próprios |
| 72–79 sopros (flauta etc.) | flauta | FM flauta |
| 80–87 synth lead | lead | FM lead |
| 88–95 synth pad | pad | FM pad |
| 96–103 efeitos synth | fx_synth | FM fx (aproximação) |
| 104–111 étnicos | etnico | FM étnico (aproximação) |
| 112–119 percussivos melódicos | percussivo | FM percussivo |
| 120–127 efeitos sonoros | fx_synth | aproximação documentada |

Distribuição e presença são medidas por stem (render isolado de
melodia/contramelodia/harmonia/baixo/bateria/PSG): nenhum stem
presente pode ficar inaudível nem dominar a melodia. Harmonia no
mesmo registro da melodia perde volume; pad/cordas/coro mais de
uma oitava acima descem uma oitava (registrado em `mix` na
auditoria).

### Tradução de bateria (GM 27–87 → Mega Drive)

Distribuição fixa e musical, sem descarte silencioso — toda nota
de percussão vira um tipo com destino; conflito no mesmo passo
segue a prioridade kick > snare > crash > clap > tom > hat aberto
> hat fechado > ride > perc, com *fallback* de canal quando existe
(crash/clap caem p/ noise se o PCM2 estiver ocupado) e tudo
contabilizado (`bateria_por_tipo`, `bateria_fallbacks`,
`descartes_bateria`).

| Notas GM | Tipo | DualPCM | SMPS |
|---|---|---|---|
| 35–36 bumbo | kick | PCM1 (fundação, só kick) | DAC $81 |
| 38/40 caixa | snare | PCM2 | DAC $82 |
| 39 palmas | clap | PCM2 (fallback noise) | DAC $82 (fallback noise) |
| 41/43/45/47/48/50 toms, 60–66 bongô/conga/timbale, 78–79 cuíca, 86–87 surdo | tom | PCM2 com pitch pela nota | DAC timpani $88–$8B |
| 42/44 chimbal fechado/pedal | hat_fechado | noise PSG, envelope curto | noise PSG3 |
| 46 chimbal aberto | hat_aberto | noise PSG, envelope longo | noise PSG3 |
| 49/52/55/57 crash/china/splash | crash | PCM2 (corpo) ou noise aberto | noise PSG3 longo |
| 51/53/59 ride/cúpula | ride | noise PSG médio | noise PSG3 |
| 54/69/70/73/74/82 pandeirola/cabasa/maraca/guiro/shaker, 27–30 efeitos | perc_noise | noise PSG curto | noise PSG3 |
| 31–34/37/56/58/67/68/71/72/75–77/80/81/83–85 cowbell/agogô/claves/bloco/triângulo/etc. | perc | blip quadrado PSG de apoio (sem roubar célula de harmonia) | noise PSG3 |

Volume por tipo normalizado com piso audível e velocity
respeitada e reforçada (saturação + cauda + camada FM/noise):
kick 124–127, snare 122–127, tom 120–127, hats/ride
no noise 12–15 (de 15) — bateria presente sem engolir a melodia.
Samples kick/snare/tom do soundfont **TheRealCounterGM** (Andrew
Lima) com saturação suave p/ corpo; SMPS usa os samples DAC do
Sonic 1.

**Bateria do MP3 guia** (padrão ligado no modo estrito com
`--mp3`; desligue com `--sem-bateria-guia`): o guia é analisado
em envelope grave (<150 Hz, kick) e agudo/ruidoso (>3 kHz,
snare/hat) por semicolcheia. Se o MIDI já tem bateria boa, só o
volume dela é reforçado pela força detectada no guia. Se o MIDI
tem bateria fraca/ausente e o guia tem bateria clara, um padrão
conservador é inferido dos picos do MP3 (kick/snare detectados +
hat em colcheias onde há energia aguda contínua), marcado como
inferido na auditoria (`bateria_guia`). O guia também gera
`alertas_presenca`: energia forte numa banda sem instrumento
correspondente no MIDI vira alerta — instrumento sem fonte não é
inventado. Limite: detecção por envelope em mix densa é
aproximada (baixo e kick se confundem na banda grave).


### Auditoria (`auditoria.json` / `auditoria-smps.json`)

Notas de entrada/mantidas/descartadas por motivo, função e canal
alvo; canais classificados com o porquê; erro de quantização para a
grade de semicolcheia; completude de tríade em tempo forte
antes/depois; BPM usado e eventos de tempo; pitch bend/pan/sustain
contados. DualPCM: duração MIDI × render, pico/RMS do WAV e onsets
lidos de volta do `.fur`. SMPS: tempo escolhido e BPM resultante,
vozes, bytes por canal e **validação estrutural do `.bin`** (parser
próprio relê header/ponteiros/streams e confere notas e durações
por canal contra o arranjo).

### Exemplo

`exemplos/vidro-e-sol.mid` é um tema original curto (melodia,
harmonia, baixo e bateria GM). Rode:

```sh
python3 mid2md.py exemplos/vidro-e-sol.mid -o saida
```

e compare com `exemplos/vidro-e-sol-md.mp3` /
`exemplos/vidro-e-sol-md.fur` já gerados.

### Build multiplataforma

- **Zipapp** (arquivo único, precisa de Python 3):
  ```sh
  mkdir -p /tmp/mid2md-zipapp && cp mid2md.py /tmp/mid2md-zipapp/__main__.py
  python3 -m zipapp /tmp/mid2md-zipapp -p '/usr/bin/env python3' -o mid2md.pyz
  ```
  O `mid2md.pyz` deste repositório foi gerado e testado assim no
  Linux (perfis DualPCM e SMPS, números idênticos ao script).
- **Executável sem Python** (PyInstaller onefile):
  ```sh
  pip install pyinstaller
  pyinstaller packaging/mid2md.spec   # gera dist/MID2MD[.exe]
  ```
  Não havia PyInstaller no ambiente de desenvolvimento desta fase,
  então o build local não foi executado aqui — spec e CI estão
  prontos e o smoke test roda no CI. Honestidade: binário
  Windows/Mac **não** foi testado localmente.
- **CI** (`.github/workflows/build.yml`): matriz
  windows-latest/macos-latest/ubuntu-latest gera
  `MID2MD-win.exe`/`MID2MD-macos`/`MID2MD-linux` como artifacts
  (manual via *workflow_dispatch* ou em tag `v*`, que também anexa
  os executáveis à release), com smoke test SMPS em cada SO.

### Limites honestos

- **Timbre FM é aproximação**, não reprodução 1:1 do instrumento
  GM/XG. Notas/ritmo/estrutura são fiéis dentro da polifonia do
  perfil; camadas que dobram o mesmo tom são fundidas.
- **Pitch bend não aplicado** (contado e reportado). Pan duro
  (L/centro/R): no SMPS a partir do pan MIDI; no DualPCM pelo
  refinamento contra o guia (sem guia/refinamento, centro).
- **Mudança de tempo**: usa o tempo dominante e reporta os eventos.
- **Grade de semicolcheia**: triplets/32nds quantizados p/ a linha
  mais próxima (erro reportado).
- **SMPS ainda não testado em ROM/emulador** — validação é
  estrutural (parser próprio) contra a especificação documentada.
  O primeiro teste real é montar o `.asm` numa disassembly Sonic 1.
- **"Todos os jogos modificáveis"** = cobertura por família de
  driver, não patch universal (ver `docs/compatibilidade.md`).
- Músicas muito longas: DualPCM tem limite de 256 orders/patterns
  por canal do formato `.fur` (erro claro se estourar).

### Próximos passos

1. Testar o `.asm` SMPS montado numa disassembly Sonic 1 (emulador)
   e ajustar o que o ouvido apontar.
2. Exportadores seguintes por família: Echo (ESF), Fractal (via
   Furnace), MDSDRV (MML), GEMS — ordem e justificativa em
   `docs/compatibilidade.md`. XGM2 já é viável hoje via `.vgm`.
3. Timbre por instrumento a partir do guia (stems + otimizar FM
   por espectro de cada camada); hoje o refinamento ajusta
   brilho/volumes globais medidos contra o guia inteiro.
4. Pitch bend no DualPCM via efeitos do Furnace; andamento
   variável por seção.

## Graphical interface (Qt) / Interface gráfica (Qt)

EN: `mid2md_gui.py` is a Qt (PySide6) window for Windows, Linux and
macOS: drag .mid/.mod/audio files in, pick the driver
(DualPCM/PCM/SMPS), optional MP3/FLAC guide, optional vocals and a
patches folder, press Convert and read the same log + `auditoria.json`
as the CLI, with a button to open the output folder. Install with
`pip install -r requirements-gui.txt`, then run `MID2MD-GUI.bat`
(Windows), `./mid2md-gui.sh` (Linux/macOS) or
`python mid2md_gui.py`. A windowed single-file build is available via
`pyinstaller packaging/mid2md-gui.spec` (the same executable also runs
the CLI with `--cli`). The CLI itself stays stdlib-only. `requirements-gui.txt` pins
PySide6 < 6.10 on purpose: Qt 6.10+ official binaries raised the CPU
baseline and crash with "Illegal instruction" on old CPUs without AVX
(e.g. Sandy Bridge Celeron/Pentium); the Linux GUI release asset
(`MID2MD-GUI-linux`) is built with PySide6 6.9.x for those machines.

PT: `mid2md_gui.py` é uma janela Qt (PySide6) para Windows, Linux e
macOS: arraste arquivos .mid/.mod/áudio, escolha o driver
(DualPCM/PCM/SMPS), guia MP3/FLAC opcional, vocal opcional e pasta de
patches, aperte Converter e leia o mesmo log + `auditoria.json` da
CLI, com botão para abrir a pasta de saída. Instale com
`pip install -r requirements-gui.txt` e rode `MID2MD-GUI.bat`
(Windows), `./mid2md-gui.sh` (Linux/macOS) ou
`python mid2md_gui.py`. Executável único sem console:
`pyinstaller packaging/mid2md-gui.spec` (o mesmo executável roda a CLI
com `--cli`). A CLI continua só com a stdlib. O `requirements-gui.txt` fixa
PySide6 < 6.10 de propósito: os binários oficiais do Qt 6.10+ subiram
a base de CPU e caem com "Instrução ilegal" em CPUs antigas sem AVX
(ex.: Celeron/Pentium Sandy Bridge); o executável Linux da GUI na
release (`MID2MD-GUI-linux`) é montado com PySide6 6.9.x pra essas
máquinas.
