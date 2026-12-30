# Changelog

All notable changes to MID2MD are documented in this file.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

[Português abaixo](#português).

## [0.2.1] - 2026-12-30

### Fixed

- **Linux GUI "Illegal instruction" on old CPUs**: `requirements-gui.txt`
  now pins `PySide6>=6.5,<6.10`. Qt 6.10+ official binaries raised the
  CPU baseline and crash before opening on CPUs without AVX (reported on
  a Positivo N14HV, Sandy Bridge, Debian 13). The `MID2MD-GUI-linux`
  release asset is rebuilt with PySide6 6.9.x (old manylinux_2_28
  baseline). Real-hardware confirmation is the reporter's test.

## [0.2.0] - 2026-12-29

### Added

- **Qt graphical interface** (`mid2md_gui.py`, PySide6, Windows/Linux/
  macOS): drag-and-drop files, driver/guide/vocals/patches options,
  convert button, CLI log + audit view and open-output-folder button.
  Launchers `MID2MD-GUI.bat` / `mid2md-gui.sh`, `requirements-gui.txt`
  and a windowed PyInstaller spec (`packaging/mid2md-gui.spec`).

### Fixed

- **Vocal phrase vs. melody instrument**: the vocal map now uses
  hysteresis — a sung phrase extends over neighbouring bars with
  weaker voice (RMS >= 15% of peak: breaths, phrase entry/exit)
  and covers a 1-bar pause between sung bars. Where there is a
  phrase, only the voice plays the lead role: FM melody,
  counter-melody, high-register harmony from lead families
  (sax/reed/brass/solo strings), PSG melody doubling/echo and
  detected guitar solo are removed; the melody instrument only
  returns in truly instrumental sections. (Removing only the
  melody left a synth-strings counter-melody and high brass
  sounding like a sax competing with the voice.)
- **Rhythm/solo guitar presence**: rhythm guitar (power chords)
  now outranks harmony for FM channels (most of its notes used
  to fall to square-wave PSG and vanish), with a 2-carrier
  high-feedback `dist` patch, volume floor, center pan and no
  darkening from timbre refinement. Guitar solos use a cutting
  `solo_dist` patch, same-pitch plus octave-up FM doubling at
  full volume, octave-up PSG doubling and strong accompaniment
  ducking (-20 FM columns; the rhythm guitar's volume floor now
  drops with the ducking instead of cancelling it and masking
  the solo with the same distortion timbre).

- **SF2 program-sample tuning sign**: coarse/fine tune are added
  to the played pitch, so the effective root is
  `root - coarse - fine/100`. Adding them instead played a real
  Impact Hit (fine tune -147 cents) 2.94 semitones sharp —
  audibly out of tune against the song. Validated against
  FluidSynth rendering of the same SF2.

### Added

- **FLAC guide support**: the audio guide (`--mp3`, now also
  `--guia`) accepts `.flac` — and, through the same ffmpeg decode
  path, `.wav`/`.ogg`/`.m4a` — everywhere an MP3 guide worked
  (strict mode, refinement, `--vocal`). Unsupported guide formats
  now fail with a clear error.

- **Program sample (`--sample-programa PROGRAM=FILE`)**: a real
  sample (.sf2 preset or .wav) plays that GM program's notes on
  PCM instead of the FM patch (e.g. an Impact Hit replacing the
  Orchestral Hit), with PCM priority and the drum channel
  reserved for 4 steps so the tail is not cut. SF2 zones now
  honor `overridingRootKey`, coarse/fine tune, attenuation and
  the global instrument zone — ignoring the root key played one
  real-world hit two octaves too high and nearly inaudible.
- **Guitar solo detection**: a rhythm-guitar channel that turns
  into a solo (high notes, high velocity, melody absent in the
  bar) is reclassified per section as counter-melody on FM with
  the guitar patch and priority over harmony/arpeggio; PSG is
  only echo/doubling, never the solo voice.

## [0.1.0] - 2026-12-28

First public release. MID2MD was built and tested on 2026-12-27/28
against real songs (a game soundtrack MIDI, a full gospel recording
with guide MP3, DX7 patch banks and a classic tracker module) and
published as v0.1.0 with everything below already working.

### Added

- **Core arranger**: reads any GM/XG `.mid`, classifies channels by
  musical function (most notable melody, bass, harmony, arpeggio,
  rhythm, counter-melody, drums) and distributes notes across the
  target driver's channels with Master System-style rules (fixed
  function per channel, full triad on strong beats, melody > bass
  root > third > fifth priority), with a full audit of what was
  kept, discarded, and why.
- **Driver profiles**: `dualpcm` (YM2612 FM1–5 + 2 PCM channels at
  13,750 Hz on channel 6 + SN76489 PSG), `pcm` (classic mono PCM,
  one DAC channel), and `smps` (Sonic 1 SMPS `.bin` + SMPS2ASM
  `.asm` from the same tokens; structurally validated, not yet
  play-tested inside a ROM). Compatibility matrix in
  `docs/compatibilidade.md` (Echo/Fractal/MDSDRV/GEMS planned).
- **GM/XG → FM instrument mapping** by family/subfamily (16 GM
  families), drums translated in full (kick/snare/toms on PCM,
  hats/ride on PSG noise, priority kick > snare > crash > clap >
  tom > hat > ride > percussion).
- **Multi-MIDI + MP3 guide, strict mode by default**: every source
  is measured against the guide (harmonic chroma + onset envelope);
  a single proven main source supplies melody/bass/harmony,
  incompatible sources/tracks are rejected with the reason
  recorded, key/offset/tempo are aligned, and harmony notes that
  clash with the chord on strong beats are filtered. Free mixing
  only via `--sem-estrito`.
- **Guide refinement** (default in strict mode): structure measured
  by chroma DTW (repeated sections restored, applause/outro
  excluded), per-note dynamics from the guide, drum hits checked
  against the guide, iterative brightness matching, hard L/R pan
  and PSG echo. `--sem-refinar` turns it off.
- **Channel filling and PCM reinforcement**: empty PSG/FM space is
  filled only in gaps (triad arpeggio, melody octave echo, square
  bass doubling, real harmony voices) and drums get saturation,
  ceiling volume and layered FM/noise reinforcement, so every FM,
  PCM and PSG channel works and the drums are actually audible.
- **MP3/audio without MIDI**: transcription via Basic Pitch
  (draft quality, declared as such), and — when the separator is
  installed — Demucs `htdemucs` stems by default, transcribed per
  role (vocals → melody, bass → monophonic low line, other →
  harmony, drums → onsets from the drum stem, BPM estimated from
  the drum stem). `--sem-separar` falls back to the full mix.
- **Optional vocals on DualPCM** (`--vocal`): the guide's voice,
  separated with Mel-Band Roformer, plays on PCM2 at 13,750 Hz
  replacing the instrument that carried the melody, mixed to the
  song's tempo; drums reroute (kick stays on PCM1, snare/toms move
  to noise where the voice plays). Cached by hash; requires
  `--mp3` + `--driver dualpcm`.
- **Custom patches**: DX7 SysEx banks (`.syx` VMEM/VCED), Furnace
  `.fui`, `.opm`, `.tfi` and DefleMask Genesis `.dmp` (v8/9/11),
  applied per melody, per GM family/function or from a personal
  folder (`--patch`, `--patch-familia`, `--patches`), with origin
  and conversion recorded in the audit.
- **Tracker `.mod` support**: ProTracker 4-channel and 6/8/16/32
  variants, with a sample→instrument translator (percussive →
  PCM/noise drums, short one-shot → PCM, looped sustained → FM
  patch from spectral analysis, square loop → PSG). Untranslated
  effects (arpeggio, vibrato…) are counted in the audit, never
  faked.
- **Exports**: editable Furnace `.fur`, `.vgm`/`.vgz`, `.wav`,
  `.mp3`, `.flac`, plus SMPS `.bin`/`.asm`.
- **Launchers and packaging**: `MID2MD.bat` (Windows),
  `MID2MD.command` (macOS), `mid2md.sh` (Linux), single-file
  `mid2md.pyz` zipapp, PyInstaller spec and a GitHub Actions
  Windows/macOS/Ubuntu build matrix. Python 3 required; Windows
  and macOS binaries not yet built/tested locally.
- Bilingual README (English first, complete Portuguese), MIT
  license, AI assistance notice in both languages.

### Fixed

- **DX7 6→4 operator conversion preserves modulator→carrier
  pairs**: the first conversion kept the loudest carriers and
  dropped the attack modulator (the classic E.PIANO 1 lost its
  tine and sounded wrong). Pairs are now scored by carrier level
  plus modulator character, the YM2612 algorithm follows the pair
  structure (2 pairs → alg 4), modulator levels are rescaled with
  a floor, and sustained patches no longer die in under a second.
- **`.mod` sample tuning calibration**: module samples carry no
  declared base note, so assuming every sample was in tune put
  each instrument in a different key. Each melodic sample's real
  fundamental is now measured (harmonic sum + autocorrelation),
  finetune is honored, FM/PSG instruments get an integer shift,
  melodic PCM gets a corrected base note, and PCM drums play at
  the written period ratio. Residual tuning is recorded per
  sample in the audit.

---

<a id="português"></a>

## Português

Todas as mudanças relevantes do MID2MD estão documentadas neste
arquivo. O formato segue o
[Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/) e o
projeto adere ao [Versionamento Semântico](https://semver.org/lang/pt-BR/).

## [0.2.1] - 2026-12-30

### Corrigido

- **GUI Linux "Instrução ilegal" em CPU antiga**: o
  `requirements-gui.txt` agora fixa `PySide6>=6.5,<6.10`. Os binários
  oficiais do Qt 6.10+ subiram a base de CPU e caem antes de abrir em
  CPUs sem AVX (relato num Positivo N14HV, Sandy Bridge, Debian 13). O
  executável `MID2MD-GUI-linux` da release foi remontado com PySide6
  6.9.x (base antiga manylinux_2_28). A confirmação em hardware real é
  o teste de quem relatou.

## [Não lançado]

### Corrigido

- **Frase vocal x instrumento da melodia**: o mapa vocal agora
  usa histerese — a frase cantada estende-se pelos compassos
  vizinhos com voz mais fraca (RMS >= 15% do pico: respiros,
  entrada/saída da frase) e cobre pausa de 1 compasso entre
  compassos cantados. Onde há frase, só a voz faz o papel
  solista: melodia FM, contramelodia, harmonia aguda de família
  solista (sax/reed/brass/cordas solo), dobra/eco PSG da melodia
  e solo de guitarra detectado saem; o instrumento da melodia só
  volta em trecho instrumental de verdade. (Remover só a melodia
  deixava contramelodia de cordas synth e brass agudo soando
  como sax competindo com a voz.)
- **Presença da guitarra base/solo**: guitarra rítmica (power
  chords) agora passa a harmonia na disputa por canais FM (a
  maioria das notas caía em PSG quadrado e sumia), com patch
  `dist` de 2 carriers e feedback alto, piso de volume, centro
  e sem escurecer no refinamento de timbre. Solo de guitarra
  usa patch `solo_dist` que corta, dobra FM na mesma altura e
  uma oitava acima no volume máximo, dobra PSG uma oitava acima
  e ducking forte do acompanhamento (-20 colunas FM; o piso de
  volume da guitarra base agora cai junto com o ducking, em vez
  de anulá-lo e mascarar o solo com o mesmo timbre).

- **Sinal da afinação de sample SF2 de programa**: afinação
  grossa/fina é somada à altura tocada, então a raiz efetiva é
  `raiz - grossa - fina/100`. Somar em vez de subtrair tocava um
  Impact Hit real (afinação fina -147 cents) 2,94 semitons
  acima — audivelmente fora de tom contra a música. Validado
  contra a renderização do mesmo SF2 no FluidSynth.

### Adicionado

- **Suporte a guia FLAC**: o áudio-guia (`--mp3`, agora também
  `--guia`) aceita `.flac` — e, pelo mesmo caminho de decodificação
  via ffmpeg, `.wav`/`.ogg`/`.m4a` — em tudo que aceitava guia
  MP3 (modo estrito, refinamento, `--vocal`). Formato de guia não
  suportado agora falha com erro claro.

- **Sample de programa (`--sample-programa PROGRAMA=ARQUIVO`)**:
  um sample de verdade (preset .sf2 ou .wav) toca as notas
  daquele programa GM no PCM no lugar do patch FM (ex.: um
  Impact Hit no lugar do Orchestral Hit), com prioridade no PCM
  e o canal reservado por 4 passos p/ a cauda não ser cortada.
  Zonas SF2 agora respeitam `overridingRootKey`, afinação
  grossa/fina, atenuação e a zona global do instrumento —
  ignorar a raiz tocava um hit real duas oitavas acima e quase
  inaudível.
- **Detecção de solo de guitarra**: canal de guitarra rítmica
  que vira solo (notas agudas, velocity alta, melodia ausente
  no compasso) é reclassificado por trecho como contramelodia
  FM com patch de guitarra e prioridade sobre
  harmonia/arpejo; PSG só eco/dobra, nunca a voz do solo.

## [0.1.0] - 2026-12-28

Primeiro lançamento público. O MID2MD foi construído e testado em
27–28/12/2026 contra músicas reais (um MIDI de trilha de jogo, uma
gravação gospel completa com MP3 guia, bancos de patches DX7 e um
módulo tracker clássico) e publicado como v0.1.0 já com tudo
abaixo funcionando.

### Adicionado

- **Arranjador central**: lê qualquer `.mid` GM/XG, classifica os
  canais por função musical (melodia mais notável, baixo, harmonia,
  arpejo, rítmica, contramelodia, bateria) e distribui as notas
  pelos canais do driver alvo com regras estilo Master System
  (função fixa por canal, tríade completa em tempo forte,
  prioridade melodia > fundamental do baixo > terça > quinta), com
  auditoria completa do que foi mantido, descartado e por quê.
- **Perfis de driver**: `dualpcm` (YM2612 FM1–5 + 2 canais PCM a
  13.750 Hz no canal 6 + PSG SN76489), `pcm` (PCM mono clássico,
  um canal DAC) e `smps` (`.bin` SMPS do Sonic 1 + `.asm`
  SMPS2ASM dos mesmos tokens; validação estrutural, ainda não
  testado dentro de uma ROM). Matriz de compatibilidade em
  `docs/compatibilidade.md` (Echo/Fractal/MDSDRV/GEMS planejados).
- **Mapa de instrumentos GM/XG → FM** por família/subfamília (16
  famílias GM), bateria traduzida por inteiro (kick/snare/tons no
  PCM, hats/ride no noise do PSG, prioridade kick > snare > crash
  > clap > tom > hat > ride > percussão).
- **Multi-MIDI + MP3 guia, modo estrito por padrão**: cada fonte é
  medida contra o guia (croma harmônico + envelope de onsets); uma
  única fonte principal provada fornece melodia/baixo/harmonia,
  fontes/trilhas incompatíveis são rejeitadas com o motivo
  registrado, tom/offset/andamento são alinhados e notas de
  harmonia que chocam com o acorde em tempo forte são filtradas.
  Mistura livre só com `--sem-estrito`.
- **Refinamento pelo guia** (padrão no modo estrito): estrutura
  medida por DTW de croma (seções repetidas restauradas, aplausos
  e outro fora), dinâmica por nota vinda do guia, bateria
  conferida contra o guia, brilho casado iterativamente, pan duro
  L/R e eco no PSG. `--sem-refinar` desliga.
- **Preenchimento de canais e reforço PCM**: espaço vazio de
  PSG/FM é preenchido só nos vãos (arpejo da tríade, eco da
  melodia em oitava, dobra quadrada do baixo, vozes reais de
  harmonia) e a bateria ganha saturação, volume no teto e camada
  de reforço FM/noise, para todos os canais FM, PCM e PSG
  trabalharem e a bateria se ouvir de verdade.
- **MP3/áudio sem MIDI**: transcrição via Basic Pitch (qualidade
  de rascunho, declarada como tal) e — com o separador instalado —
  stems Demucs `htdemucs` por padrão, transcritos por papel
  (vocal → melodia, baixo → linha grave monofônica, resto →
  harmonia, bateria → onsets do stem de bateria, BPM estimado do
  stem de bateria). `--sem-separar` volta à mix completa.
- **Vocal opcional no DualPCM** (`--vocal`): a voz do guia,
  separada com Mel-Band Roformer, toca no PCM2 a 13.750 Hz
  substituindo o instrumento que fazia a melodia, mixada no
  andamento da música; a bateria se reorganiza (kick continua no
  PCM1, snare/tons vão para o noise onde a voz toca). Cache por
  hash; exige `--mp3` + `--driver dualpcm`.
- **Patches personalizados**: bancos SysEx DX7 (`.syx`
  VMEM/VCED), `.fui` do Furnace, `.opm`, `.tfi` e `.dmp`
  DefleMask Genesis (v8/9/11), aplicados na melodia, por
  família/função GM ou de uma pasta pessoal (`--patch`,
  `--patch-familia`, `--patches`), com origem e conversão
  registradas na auditoria.
- **Suporte a `.mod` de tracker**: ProTracker 4 canais e
  variantes 6/8/16/32, com tradutor sample→instrumento
  (percussivo → bateria PCM/noise, one-shot curto → PCM,
  sustentado com loop → patch FM por análise espectral, quadrada
  em loop → PSG). Efeitos não traduzidos (arpejo, vibrato…) são
  contados na auditoria, nunca fingidos.
- **Exports**: `.fur` editável do Furnace, `.vgm`/`.vgz`, `.wav`,
  `.mp3`, `.flac`, mais `.bin`/`.asm` SMPS.
- **Lançadores e empacotamento**: `MID2MD.bat` (Windows),
  `MID2MD.command` (macOS), `mid2md.sh` (Linux), zipapp de arquivo
  único `mid2md.pyz`, spec do PyInstaller e matriz de build
  Windows/macOS/Ubuntu no GitHub Actions. Requer Python 3;
  binários Windows e macOS ainda não buildados/testados
  localmente.
- README bilíngue (inglês primeiro, português completo), licença
  MIT, aviso de auxílio de IA nos dois idiomas.

### Corrigido

- **Conversão DX7 6→4 operadores preservando pares
  modulador→carrier**: a primeira conversão guardava os carriers
  de maior nível e jogava fora o modulador de ataque (o E.PIANO 1
  clássico perdeu o tine e soou errado). Agora os pares são
  pontuados por nível do carrier mais caráter do modulador, o
  algoritmo do YM2612 segue a estrutura de pares (2 pares → alg
  4), os níveis de modulador são reescalados com piso e patches
  sustentados não morrem mais em menos de um segundo.
- **Calibração de afinação de sample `.mod`**: sample de módulo
  não declara nota base, então assumir todo sample afinado punha
  cada instrumento num tom. Agora a fundamental real de cada
  sample melódico é medida (soma harmônica + autocorrelação), o
  finetune é respeitado, instrumentos FM/PSG recebem shift
  inteiro, PCM melódico ganha nota base corrigida e a bateria PCM
  toca na razão do período escrito. O resíduo de afinação fica
  registrado por sample na auditoria.

[0.1.0]: https://github.com/AndrewLimaOS/mid2md
