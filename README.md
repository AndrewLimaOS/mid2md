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
Exemplo original em `exemplos/` (MIDI composto para este
repositório + arranjo gerado).

## Filosofia: arranjador que ouve e decide, não misturador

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

## Como usar

```sh
# Perfil DualPCM (Furnace): .fur editável + exports de áudio/VGM
python3 mid2md.py <entrada.mid> -o <dir_saida>

# Perfil PCM mono clássico (YM2612 canal 6 = 1 DAC, sem DualPCM)
python3 mid2md.py <entrada.mid> -o <dir_saida> --driver pcm

# Perfil SMPS (Sonic 1): .bin + .asm SMPS2ASM p/ disassembly
python3 mid2md.py <entrada.mid> -o <dir_saida> --driver smps
python3 mid2md.py <entrada.mid> -o <dir_saida> --driver smps --loop

# MIDI + MP3 guia: modo estrito + REFINAMENTO contra o guia são o
# PADRÃO (fonte principal provada, rejeições, filtro harmônico,
# estrutura/dinâmica/bateria/timbre/pan/eco medidos contra o MP3);
# --sem-refinar desliga o refinamento; --sem-estrito volta à
# mistura livre (não recomendado)
python3 mid2md.py <entrada.mid> --mp3 <guia.mp3> -o <dir_saida>
python3 mid2md.py <entrada.mid> --mp3 <guia.mp3> --sem-refinar -o <dir_saida>

# Vários MIDIs da mesma música (seleção dos melhores instrumentos)
python3 mid2md.py a.mid b.mid c.mid -o <dir_saida>
python3 mid2md.py a.mid --midi b.mid --mp3 guia.mp3 -o <dir_saida>

# MP3/áudio sem MIDI (transcreve com Basic Pitch e arranja)
python3 mid2md.py <entrada.mp3> -o <dir_saida>
python3 mid2md.py <entrada.mp3> --separar -o <dir_saida>  # stems via Demucs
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

### Saídas por perfil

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
`--separar`, `--furnace <caminho>`, `--ffmpeg <caminho>`.

### Todos os canais trabalhando (preenchimento musical)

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

## Como usar MP3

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

### Refinamento contra o guia (padrão no modo estrito)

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
aproximação do instrumento gravado e o vocal da gravação vira
melodia FM, não voz. Sem Furnace, os passos 1–3 e 5 rodam mesmo
assim; só a iteração de timbre é pulada e registrada.

**Sem MIDI (transcrição):** passe o áudio como entrada.

```sh
python3 mid2md.py musica.mp3 -o saida            # .mp3/.wav/.ogg/.flac
python3 mid2md.py musica.mp3 --separar -o saida  # stems (Demucs) antes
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
`--separar` usa o **Demucs** (pesado, PyTorch) p/ separar
vocals/bass/other e transcrever cada stem num canal MIDI próprio
(bateria não é transcrita). A saída guarda **`transcrito.mid`** p/
você revisar e corrigir antes de confiar no arranjo: transcrição de
mix densa erra, notas fantasmas aparecem e a bateria some — é
rascunho, nunca 1:1. Medido em teste (render DualPCM de volta p/
MIDI): 960 notas transcritas, precisão de onset 61,8% e recall
35,8% contra as notas melódicas do MIDI original (tolerância 50 ms).
Nos lançadores, arraste só o `.mp3`/`.wav`.

Para importar em jogos modificáveis, veja
[`docs/compatibilidade.md`](docs/compatibilidade.md): a cobertura é
por **família de driver** (SMPS, GEMS, Echo, Fractal, MDSDRV, XGM2,
Furnace/DefleMask, VGM) — não existe patch universal, porque a
inserção numa ROM específica depende do disassembly/espaço daquele
jogo. O MID2MD gera o arquivo importável de cada família + o guia.

## Vários MIDIs da mesma música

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

## Arquitetura em camadas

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

## Tradução de instrumentos (GM/XG → Mega Drive)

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

## Tradução de bateria (GM 27–87 → Mega Drive)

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


## Auditoria (`auditoria.json` / `auditoria-smps.json`)

Notas de entrada/mantidas/descartadas por motivo, função e canal
alvo; canais classificados com o porquê; erro de quantização para a
grade de semicolcheia; completude de tríade em tempo forte
antes/depois; BPM usado e eventos de tempo; pitch bend/pan/sustain
contados. DualPCM: duração MIDI × render, pico/RMS do WAV e onsets
lidos de volta do `.fur`. SMPS: tempo escolhido e BPM resultante,
vozes, bytes por canal e **validação estrutural do `.bin`** (parser
próprio relê header/ponteiros/streams e confere notas e durações
por canal contra o arranjo).

## Exemplo

`exemplos/vidro-e-sol.mid` é um tema original curto (melodia,
harmonia, baixo e bateria GM). Rode:

```sh
python3 mid2md.py exemplos/vidro-e-sol.mid -o saida
```

e compare com `exemplos/vidro-e-sol-md.mp3` /
`exemplos/vidro-e-sol-md.fur` já gerados.

## Build multiplataforma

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

## Limites honestos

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

## Próximos passos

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
