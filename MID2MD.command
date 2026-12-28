#!/bin/bash
# MID2MD - lancador para macOS (dois cliques no Finder; arraste 1 ou varios arquivos).
# Uso:
#   ./mid2md.sh musica.mid                  (MIDI -> Mega Drive)
#   ./mid2md.sh a.mid b.mid c.mid           (varios MIDIs da mesma musica)
#   ./mid2md.sh musica.mid guia.mp3         (MIDI + MP3 guia)
#   ./mid2md.sh musica.mp3                  (MP3 sem MIDI: transcreve)
# Opcoes extras no fim: --mp3-mix, --driver smps, --loop, --separar
AQUI="$(cd "$(dirname "$0")" && pwd)"
MIDIS=(); GUIA=""; AUDIO=""; OPCOES=()
for arg in "$@"; do
  case "$arg" in
    --*) OPCOES+=("$arg") ;;
    *.mid|*.midi|*.MID|*.MIDI) MIDIS+=("$arg") ;;
    *.mp3|*.wav|*.ogg|*.flac|*.MP3|*.WAV)
      if [ ${#MIDIS[@]} -gt 0 ] && [ -z "$GUIA" ]; then GUIA="$arg";
      else AUDIO="$arg"; fi ;;
    *) OPCOES+=("$arg") ;;
  esac
done
if [ ${#MIDIS[@]} -eq 0 ] && [ -z "$AUDIO" ]; then
  echo "Uso: ./mid2md.sh arquivo.mid [outro.mid] [guia.mp3] | arquivo.mp3"
  exit 1
fi
if [ ${#MIDIS[@]} -gt 0 ]; then ENTRADAS=("${MIDIS[@]}"); else ENTRADAS=("$AUDIO"); fi
EXTRA=()
[ -n "$GUIA" ] && EXTRA=(--mp3 "$GUIA")
NOME="$(basename "${ENTRADAS[0]}")"; NOME="${NOME%.*}"
PASTA="$(cd "$(dirname "${ENTRADAS[0]}")" && pwd)"
SAIDA="$PASTA/$NOME-mid2md"
python3 "$AQUI/mid2md.pyz" "${ENTRADAS[@]}" -o "$SAIDA" "${EXTRA[@]}" "${OPCOES[@]}"
echo
echo "Pronto. Arquivos gerados em: $SAIDA (exports .wav/.mp3/.flac incluidos)"
