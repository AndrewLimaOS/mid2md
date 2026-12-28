# MID2MD — matriz de compatibilidade por família de driver

## A honestidade central

"Importável em todos os jogos modificáveis do Mega Drive" **não**
significa um patch universal que entra em qualquer ROM. Cada jogo
usa um driver de som (ou uma variante dele), com formato de música,
banco de samples e espaço em ROM próprios. A inserção numa ROM
específica sempre depende do disassembly, do espaço livre e das
ferramentas daquele jogo.

O que o MID2MD faz — e é o máximo que uma ferramenta de arranjo pode
fazer honestamente — é gerar, a partir do mesmo arranjo interno, o
**arquivo importável de cada família de driver** + este guia de como
inserir. Cobertura por família = cobertura prática de praticamente
todos os jogos modificáveis, porque quase todo jogo de Mega Drive
cai numa destas famílias.

## Matriz

| Família | Jogos típicos | O que o MID2MD gera | Estado | Como importar |
|---|---|---|---|---|
| **SMPS** (Sega) | Sonic 1/2/3K, Flamedriver, e 100+ jogos Sega (68k e Z80) | `.bin` Sonic 1 + `.asm` SMPS2ASM | **Pronto** (validado estruturalmente; falta teste em ROM) | Ver seção SMPS abaixo |
| **PCM mono clássico** (YM2612 canal 6 = 1 DAC) | Drivers/jogos sem DualPCM | `.fur` YM2612+SN76489 (10 canais) + `.vgm`/áudio | **Pronto** | Abrir no Furnace; bateria num DAC só por prioridade |
| **Furnace / DefleMask** | Homebrew e hacks que usam tracker; edição manual | `.fur` DualPCM (e `.dmf` via Furnace) | **Pronto** | Abrir no Furnace; salvar como `.dmf` p/ DefleMask; exportar VGM/WAV/ROM conforme o sistema |
| **VGM genérico** | Players VGM, hardware VGM, conversão p/ outros drivers | `.vgm`/`.vgz` direct stream (DualPCM) | **Pronto** | Tocar em VGMPlay/hardware; converter com vgm2smps etc. |
| **XGM / XGM2 (SGDK)** | Homebrew SGDK | `.vgm` (já gerado) p/ `xgm2tool`/rescomp | **Viável hoje** com o `.vgm` atual | Ver seção XGM2 abaixo |
| **Echo** (Sik) | Homebrew Z80 | `.esf` + instrumentos EIF/envelopes EEF | Planejado (próximo) | Driver Echo no projeto; stream ESF + samples EWF |
| **Fractal Sound** | Homebrew, driver do Furnace | Módulo Furnace c/ preset Fractal | Planejado | Compor/exportar pelo Furnace usando os presets Fractal; driver no jogo |
| **MDSDRV** | Homebrew (MML/ctrmml) | `.mml` p/ ctrmml compilar | Planejado | ctrmml gera o binário p/ o driver MDSDRV no jogo |
| **GEMS** | Jogos ocidentais (EA e outros) | Sequência GEMS | Planejado (último) | Ferramentas GEMS da cena; inserção depende muito do jogo |

## SMPS (pronto)

O perfil `--driver smps` gera:

- `<nome>-smps.bin` — variante Sonic 1 (driver 68k): header com
  contagem FM 6 (inclui DAC)/PSG 3, tempo divider/principal
  calculados p/ o BPM, vozes FM de 25 bytes embutidas dos patches
  do MID2MD, DAC nos samples do Sonic 1 (`$81` kick, `$82` snare,
  `$83`/`$88`–`$8B` timpani), hi-hat no noise do PSG3.
- `<nome>-smps.asm` — o mesmo arranjo em SMPS2ASM (macros do
  `_smps2asm_inc.asm` do Flamewing), editável em texto.

Como importar:

1. **Sonic 1 (disassembly Git)**: copie o `.asm` para `sound/music/`,
   inclua o arquivo na lista de músicas do driver
   (`s1.sounddriver.asm`, tabela de ponteiros) e monte com o build
   da disassembly. O `.asm` já nasce com `smpsHeaderStartSong 1`.
2. **Sonic 2 / Sonic 3 & Knuckles / Flamedriver**: monte o mesmo
   `.asm` com `SonicDriverVer` 2/3/5 no `_smps2asm_inc.asm` da
   disassembly alvo — as macros convertem tempo principal,
   ponteiros (relativos → Z80 `$8000`) e ordem dos operadores.
   Atenção aos samples DAC: os IDs mudam entre jogos (no S3K, por
   exemplo, `$81` é snare, não kick); ajuste os `dKick/dSnare/...`
   do canal DAC ou use os equates do driver alvo.
3. **Outros jogos SMPS**: o `.asm` é o ponto de partida; variantes
   68k tipo 1/2 e Z80 diferem em flags de coordenação e banco de
   samples. A cena usa SMPS2ASM + guias de porting (SMPS Research
   Pack do ValleyBell) p/ adaptar. Músicas SMPS Z80 têm limite de
   32 KB por música — o arranjo do MID2MD é enxuto (exemplo medido:
   3.893 bytes) porque não converte de VGM, gera direto das notas.
4. **`.bin` direto**: serve p/ ferramentas que leem SMPS binário
   Sonic 1 (SMPSPlay, conversores) e como referência do que o
   `.asm` monta.

Limite atual: validado estruturalmente (parser próprio confere
header, ponteiros, notas e durações), ainda **não** montado/testado
numa ROM. Esse é o próximo passo de validação.

## XGM2 / SGDK (viável hoje)

O `.vgm` do perfil DualPCM já entra no fluxo SGDK:

1. Gere com o MID2MD (perfil DualPCM, com exports).
2. No projeto SGDK, declare o recurso no `.res`:
   `XGM2 nome_musica "nome-md.vgm"` (o rescomp chama o `xgm2tool`).
3. Toque com `XGM2_play()` (ou `XGM_startPlay()` no XGM1, com
   `XGM nome "nome-md.vgm"`).

Observações: o XGM2 tem 3 canais PCM + FM/PSG; o DualPCM do arranjo
(2 PCM) cabe. Confira o tamanho final e o uso de CPU do driver no
seu jogo. Um exportador XGM2 dedicado (sem passar pelo Furnace) é
possível no futuro, mas o caminho via VGM já funciona em princípio —
falta o teste num projeto SGDK real.

## Furnace / DefleMask (pronto)

O `.fur` DualPCM abre no Furnace Tracker p/ edição manual, exporta
VGM/WAV e salva como `.dmf` (DefleMask) pelo próprio Furnace.
É também a ponte p/ o **Fractal Sound**: o Furnace tem suporte ao
driver Fractal (presets próprios); um perfil `fractal` do MID2MD
geraria o módulo já no preset certo p/ usar no jogo.

## Planejados, em ordem recomendada

1. **Echo (ESF)** — driver Z80 livre, muito usado em homebrew,
   formato de stream documentado (ESF/EIF/EEF/EWF), 1 PCM a
   10,65 kHz + FM/PSG completos. O arranjo interno já está no
   formato certo (canais monofônicos por função); é o exportador
   de maior retorno depois do SMPS.
2. **Fractal Sound** — reaproveita o escritor `.fur` existente,
   trocando o preset p/ Fractal; esforço baixo, alcance homebrew.
3. **MDSDRV (MML)** — gerar `.mml` p/ o ctrmml compilar; driver
   moderno e popular em homebrew japonês/ocidental, mas o MML
   exige mapear vozes/envelopes p/ a sintaxe dele.
4. **GEMS** — cobre jogos ocidentais clássicos, mas as ferramentas
   e a inserção variam muito por jogo; menor retorno por esforço.
5. **XGM2 dedicado** — só se o caminho via VGM mostrar problema
   real (tamanho/CPU) num projeto SGDK de verdade.

Cada exportador novo entra como um perfil em `PERFIS` (canais,
preferências, bateria) + um escritor a partir das notas alocadas —
o alocador e as regras musicais não mudam.
