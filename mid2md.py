#!/usr/bin/env python3
"""MID2MD — arranja qualquer MIDI para o Mega Drive sozinho.

Inspirado no MID2SMPS, mas sem exigir MIDI pré-dividido em canais:
o MID2MD lê um .mid qualquer (GM/XG), classifica cada canal por
função musical e distribui as notas pelos canais do driver alvo.
(Não se chama MID2SMD porque difere uma letra do MID2SMPS existente
e .smd já é o formato de ROM do Super Magic Drive.)

Lê um arquivo .mid (GM/XG), classifica cada canal por função musical
(melodia mais notável, baixo, harmonia, arpejo, rítmica, bateria),
distribui as notas pelos canais do perfil de driver escolhido:
- dualpcm: 11 canais do preset DualPCM do Furnace Tracker
  (YM2612: FM1-5 + PCM1/2 no canal 6; SN76489: PSG1-3 + noise),
  saindo .fur editável + .vgm/.vgz/.wav/.mp3 (Furnace/ffmpeg);
- smps: 5 FM + 1 DAC + PSG1/2 + PSG3 noise (formato Sonic 1),
  saindo .bin SMPS + .asm SMPS2ASM importável em disassembly.
seguindo as regras de distribuição estilo Master System:

- função fixa por canal e por seção (4 compassos): o trio de acordes
  é dedicado e contínuo na seção, acorde nunca é cortado no meio;
- tríade completa por tempo forte, prioridade:
  melodia > fundamental do baixo > terça > quinta > arpejo/pad;
- melodia (instrumento mais notável) nunca perde o FM1;
- bateria presente (DualPCM) sem engolir a melodia;
- PSG é apoio audível, não inaudível;
- nota excedente dobra no PSG ou é descartada — sempre contabilizada
  na auditoria (JSON).

O núcleo (arranjo + .fur/.bin/.asm + auditoria) é Python 3 só com
biblioteca padrão e roda em Windows, Mac e Linux sem Furnace nem
ffmpeg; os exports de áudio/VGM são opcionais e usam Furnace/ffmpeg
se estiverem instalados (detecção por SO, flags --furnace/--ffmpeg).

Uso:
    python3 mid2md.py <entrada.mid> -o <dir_saida> [--driver dualpcm|smps]
    python3 mid2md.py <entrada.mid> --mp3 <guia.mp3> -o <dir_saida> [--mp3-mix]
    python3 mid2md.py <entrada.mid> --mp3 <guia.mp3> --vocal -o <dir_saida>
    (opcional: voz do guia separada com Mel-Band Roformer tocando no
    PCM2 do DualPCM, substituindo a melodia FM onde há vocal)
    python3 mid2md.py <entrada.mp3> -o <dir_saida> [--separar]
    (áudio sem MIDI é transcrito com o Basic Pitch, se instalado;
    exports de áudio: .wav + .mp3 + .flac nos dois perfis)

Só biblioteca padrão do Python 3 (sem pip). Os samples de bateria
(kick/snare/tom, unsigned 8-bit a 11250 Hz) vêm do soundfont
TheRealCounterGM, de Andrew Lima, extraídos pelo mesmo caminho já
validado em projeto anterior do autor e
embutidos em base64 para a CLI não depender de numpy/SF2.

Crédito público: Andrew Lima. Nada é publicado por esta ferramenta.
"""
import argparse
import array
import base64
import gzip
import hashlib
import json
import math
import os
import platform
import re
import shutil
import struct
import subprocess
import sys
import wave
import zlib
from collections import Counter, defaultdict

AUTOR = 'Andrew Lima'
SISTEMA = 'Sega Genesis/Mega Drive (DualPCM)'
SR_DAC = 11250
SR_VOCAL = 13750  # taxa de cada canal PCM do DualPCM (13.750 Hz)
# kick, snare, tom (TheRealCounterGM) — ver docstring acima.
DRUM_B64 = [
    'gH9zdHRsWVxqUkZKV0IgLj0pGhsrHxcaLCEhGBQTWR4LK58bVr4Xb0m+rW+8yYjLzs7V293f4+Xl4+zp7PDr9fH29Pf2+vf5+Pn6+Pv49/v48vnr5fXm5bfV6KCswoqnp5aYhIlsdHVicl9FX1RMTyY8SzExHzQxFiAiEhQVDhcMCAkHBgUEBQMEBAMCBQQDBQUFCAcHCQoKDAsMDQwNDQ4NDg8PEBEREhMTGSEaJzAtPDNSQFhrW2Nxg3qHlJKYlqextLW7yMDK09jT1Nrc397k6uby5uXy5uvp4vXs7O/p5urm5+Lg79vQ5NnV1NjRzdLIzc3DxsS8xsHAurzDuLC4t7Owsq+ura2hqa+ap6efoaOimJqcmpyWmJuWlpeWk46OjYmOjYqHgYeEfYWBfn59enx4cXd1dHdvcHFua2traW1samlqbGhqaGtoZ25rbWxrbWxvbW1zcG9ycm90dHR2c3R6fXVyf3x4fnp5f4F+eYSBfIGBf4CCg4KDhH+Ch3+AhoSCg4OAg4J/hoWDhoGDhoCEhoSEhYSEiIaDhYaFhYmJg4iKhoqKiIyOjI2Nj5CPkY+Sk5WWlJaXmJmZmpycnZ2foaCfo6Wipaekp6empqinpqeopqeopaWjpKOiop+hoJ2cnZuamJiXlpSUlJGRkI+OjYyNi4iJhoWFhISCgYB/gH18ent5eHh3dnRzdHRycnJwb25ubmtqa2pqaGloaGZmZ2ZlZmVlZGZjZmVlY2RmZWVlYmVkY2JiYmNiYWFgYWBgXmBfXl9eX19eXV1eXVxdXVxbWltcXFtbWltaWlpbW1xbXFtdXFtdXl9dXl9fYWBiY2RjZWZnaGlpa2ttbm5vcXJzc3V2dnd5eXp7fH5/gH+ChIWFhYeIiIqKi4qMjY2Oj4+PkJCRkJCRkZGRkpGRkpGRkJKRkZGPkJCQkJCQj46Oj4+Pjo6Ojo6Ojo2Ojo6OjY2MjI2NjIyNjIyMi4uMiouLioqKi4uKiYmKiYmJiYmJiYeIiIeIhoeFh4WFhYWFg4WEhIOEg4ODg4OCgoKCg4KCgoODgoODgoODg4ODg4OEgoODgoOCgoKCgYGAgYF/f359fn18fHt6enp5eHd4d3V2dnV0dHR0dHJzcnNycXFxcHBwcHBvb29ub25ubW1tbWxsbGxsbGtsa2tra2tra2tra2xrbGxtbG1tbm5tb29ucHBxcXJycnN0dHR1dXZ3d3h4eHp6enp7e3t8fH1+fn9+f4CAgYGDgoODhISFhoaHh4iIiYmJioqLi4uLi4yLi4uMjIyMi4yLi4uLjIuLi4uLiouKioqKi4qKi4mKiIqJiImJioiJiImJiYiIiYiJiYmJiIqJiYmJioiJiYqJioqJioqKioqJiYiJiImJiIiIh4eHh4aGhoWFhoSFhISDg4ODgoKCgoKBgYCAgICBgICAgYGAgYCBgIGBgYCAgICBgYCBgIGBgYGBgIGBgICAf3+Afn5+fn19fH18fHx7e3t7enp6enp6eXp5eHl4eXl5eXh4enl6enl6e3p7e3x7fHx8fH19fX1+fX1+fn5+fn5+fn5+fn59fX5+fn19fX19fHx8fHx8fHt7e3t7e3t7ent7ent6enp5enl5eXl5eXh4eHh4eHh4eHh4eHh5eXd4eXl4eHh6enp6e3t7fHx8fH19fX5+fn9+f3+AgIGAgYGCgYGCgoODg4ODhIODg4SDg4ODhISDg4SEhYWDhISDhISEhIWEhYWFhYWGhoaGhoeHiIeHiIeIiIiIiIeIiIiIiIiIiIiJiYiIiIiIh4eGhoeHhoaGhYWEhYWEhYSEg4SDgoOCgoKBgYKBgYCAgIB/f39/f39+fX5+fn59fX18fXx8fHx7e3x7e3t7e3t7e3t7fHt8fHx8fHx9fXx8fX1+fX5+fn5+fn9+fn5+fn5/f39/f39/f35+f39+fn5+fn5+fn59fn5+fX19fX18fHx9fXx8fHx8fHx7e3t7e3t7e3p6enp6enl6eXl5eXl5eXl5eXl5eXp5enl6ent7e3t8fHx8fHx9fX19fX59fX19fn5+fn5+fn5+fn5+fn5+fn5+fn5+fn5+fn5/f35/fn5+fn9/f35+f39/f39/f39/f39/f39/f39/gIB/gICAgICAgH+AgICAgICAgICAgICBgYGBgYGBgYGBgYGBgYGBgYGBgYGBgYGBgYKCgoKCgoKCgYGCgoGBgoKDgoKCgoOCgoODg4OCgoOCgYKCgYGBgICBgYCAgH9/gH9/f35+fn59fn19fX19fX19fX19fX19fX19fX19fX19fX19fX1+fn5+fn5+fn5+f39/f39/f39/f39/f39/gH9/f39/f39/f39/f39/f39/f39/gH9/gH9/gICAgICAgICAgICAgICAgICAgIB/gICAgH9/f39/f39/f39+f39/fn5+fn5+fn5+fn5+fn5+fX5+fn5+fn5+fn5+fn5+fn5/fn5/f35/f35+f39/f3+Af39/f4CAgIB/f4CAf39/f39/f39/f35/f39/f39/f35+fn5+fn5/fn9/f39/f39/f39/f39/gH+AgICAgICAgICAgICAgICBgYCAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICA',
    'hnh3end4eHh4d357en6GgYaCiomKiIeIhomIg4GFgICBe4N5eH15en13gHd2fHh+d3iCeXh8foZ6hX9/hoSBf4aJe4eKioeJhYyJioWJh4mIiYiCbptvpYxcdG6Uert6S1nc3k0WQWdLFhsrO3Q5Z5TareT78+Da382hWosrQk49kxUhHDx1VGhUoaCzn7C1qcXd6dHIu56CcJiAlneSVamHkXJrcEdmXk9LTyI7NzM4TD5WXG6IcI1bhIm01NXZ0rWKm4eHjoKYrsnAmJmourqpsaOfdVxzYWF0ZnB5dXxye1ZHOR4ZKTM/SFZuaIqdwLy+vaO+uq+nrYuPmZSFqZSak39VW04+UVphYFldUlpedJGLe31iXmtzflpugZmXo4aXrLi7qaGkqp6fkIxybWtveGxxa2ZvdWBsY3B3hICMjZGVpKWciIuClod0e3B2dXh6hImDjJGOlJ6QjKKOh42QlISBi5KTioKHa2x1RlROS1BdZnd6iIeHfoeJk5yRoJ2gnp+kpamPi4ufk5KRj4eNf35/cmlqXXNmaXBuYVBcT2FRbVxWd3eEkpqZjq2WqqGgm5iNoZeSkoKEjoGUfH9/fIGJhYB9eIR6eX14gn5xa25ycGdXZUtUX2BeXmpseHqKk5WYpZqem6mclpuVmZCPlJ6Ti5GFgXdybWptYWZeZVdZXHp2gpGEioN9j4OJi5SOho+Zl5SIiYWPjoWajJeGgHVwZGRsX2ZpZ2dwb3B3eX2Ij5KUmpORi4qGmYp0ioKHfX17eYCHfYmFhoR+gY2LkoeSh4mFfHuBgoRvdWpud2lzZFtra29tdXJug4aSiY2KmpKZmqCqqqmam4eLenpzd393doBweXJ2dXx0ZWVjd2p5eG97iI5+ioWKk5GZkH2CiX2BbXmBdoB+fHuJiY+Rk4iFgIGIgX2WhZKDiYJ+c3ZjcmdqZnZocmuDgYWIg4KOipKViIyQkJCTj5eUiZCHhIV5d3JrZ2Rad3dud3iAjoyEiHt/foB6b2uKkY+Mi42Il4WJd4V3fX18b2xrcHlxeHF6h4eDj4GPhYWQko+RkZmIm4aIgX6He3dwZWtwcmdyeHt/fXp+dXqEhH2Ag4KJh4OKiYWFi4qAkHmGc35+dHF1fIF+hYeEiIaGdIWLiIaMiIKGfX+Ji3aJgoF7dX14a21sa2htcXR4dXaDh5iHlZqTkomTiZ6Eio+Kk4STgHJ5dnNsal9hamRkdHaCg4OMlZuXmJePhoCCjX5+iIGJgoB9hnyCfHmDdHFzb3Jwd3t/f4CYhZqPlpKOkIR/hH5tcnV6eHRtdm9zcHF7dYV7jYKHj4uNkoiLfYqAhoeQjpWKi4p/g4iCd35rcGluamxlb29tdHR+fYuEh4CEkoyMmouTjoyXjIuPiYaBfoN4enNpcWh0anF7d4R+ho2Jj5aQk4iLfoJ4cm9tdnl7f4B+gHyHeX11d3pwdXx6fYmGhI6Ul52XnZmTi3d1eG9qXmRgZWV3bnWNeYaGk5eQlJKSl5WSio6BhYJ3eIB4eXd5anpze3VseG96dXyLf4CJfISBgn58kI2UjpqUkIV/eHhzc4J3eHFyd36BhoaGfYt/goeGgIaIiY+PkouOhoqEf357bWxnaGtnZXBld3J8eXyDgoSGjYaBj4+TkZKmj5qYlo+PjYKJhXl3a2xuZWZkcmxscXJ2iIaPg398e3V/gH18fIeQf4aPiImGg4qSkpGOi4yQhoqMgHh4g291cnNvfH1+f3B8e3t7e3N5eXN4cW14fnuBf4KEioWPl5WOj4uTiZqXnJGMjI6Fgn95fHp7cXlsY2heYWZvcXZ1dH52iYSKj4uNh5KIkoaMjouFh36DgYR/eYJ7gIqAjIZ9h4WIiIN/fYaAf4SCdXx3dnJ5f3t8fHV5b3d1ZnZ0dHp4hoOHgo+HkZKUho6Mj4uOjZGMjYWDhX1/e352dHJ1aW1saWltb357gICJgoyRjpaJiIWHhpGOkoWFf4N/fnp2d21zdmp1e3mAd4B5fnyEgouMjIWNj4qQhYJ+gIOAfnp0enV8cn99g4CFiI2Fh4OCgoR7eYN7e3t6fn53fHl3enJ3eX52gHl6eICHhIGMiJGWkJuXk5uRiI6Fgnx7fHh1fXVxdG9jb21rbWxtbnF3fH6Lh4uKiI2Rk5OWj5WKiomGg4KFeoCAhYR9fmtzdHR4cnN0dHaAh4iMkpGNjouOioh6c3hpamdqa2hxdnN0fXl/iYWJjY+PmpSXkpCOlpORioV6fH14eWxzaXNuc3N1dnt9g4OHg4GDhoeAgYSDfn1+enp9dXt0dX55hICAiYGDhYaIiYiMiImKh46IhYaEgoaFhoV/fXd8fHx9fn19dnt5dHZ4bnF1cnN3e3p9gI2LkZGTlZKTkI+NhX55c3JucHB0cXZ3eHuAiIOLhoWKhoiHh4eLg4aDioeIgXx3e3l4dHFwb3Nxe3N8en+CjouMjo2RlYyQh4WChHx9en11eXZ2fXh5hXqBfXx7eH18gX1/hH+ChYWHiIWIgYKFfn18fnd7fnh7gIJ8fICChYJ/hYOBhn6BfoF9goSEh4eIi4eKhH+AeXx2d3ZwdW91dHl6eXuFfoyChoOHg4eHhomEh4WDg4SHf4CEfoN7foF7eH59hXx9e3uCgYaFhYSHg4KLhoSKf4J6dXJ0cXJzcHd3dXh6gYCIg4mHi42GjIqLiY6IioiChoaIhYR9fXx8dnZ3dnB4cH54fH59foGBfHt6fHx8eIN/fYN/g39/f4iJioeJhYWIgoOGg4iKh4mIi4qFhoWEe4R8dnx3enh1dHZyb29tc3R0dnV5e4J+hn+ChoaKkIyRj4qRkJCNiI6FhIaFf4J/enl6dHV3dXN4eHNzeHd7e35/gH6CfoKAg4CChYSFhoeGh4eJhoiFgXt+f4WBg4GGg4aHhX+Dfnx8fHp6d3p2d3R4eXd6enV9fn+ChIaEhoWIhoyKjIyNiYmIhIiFhX6AfXt9en1+eHx2d3hzd3ZydXt8fXt7f36AgoeDhIaLhYmMiYyFjYaGg4KBfHx8f39+eX59d3yCfYF/gH1+f3d8fHx9fHqAf4GCg4SGgYKCgIKDhH1+fHyAf4F+gYGJhoeHg4WDhICEf397fX19f317fX58enp8e4B8f36BgoCCg4OCg4SEh4aDhYSChISChIR/gH1/f32AfH59fX1/fX9+gH6AfYF/f4GBgYKAgYB/gX+Af4CBgYGBgICBgYCAgIGAgICAgIGAgIGBgIGAgICAgICAgH9/gH9/f4B/f3+AgICAgICAgICAgICAgICA',
    'hIaFhIN7hHqDeYN8gXp+eH96gnp7gHmCf4B7gnuAf39/c3Z2p4dCQTuMV+G6UI6WoXQjaDqIQVFFy7FxbmS5kea/zdm4pbertZdmgF5HNEpeRElIVTFqIXNleoyQjYSwh3l+entmU2yOkXljWHZygXGVorXG06mcn6KvprrXq66gq5+YrK+Ul3udnqdpZmVjUDEzLRoSFBYZNyMeQ2ZuaFh2doOViru+ua6sobujrbWxpaGswcSlloGElpiTh5d7ho9vgImXkXKDfnxcUVFHRD9MOzw6QTo/LzE4P0JLVFNMQDtHYFZYaniGnZyoos/l5/n39uXl38zUzMSwp5qcnJCHjYGEjoyLmp2Jkoh9bWNva2RPVEZCQD1KRkpOT0xRVGtyeXl9d313fYV9fIGNk5agqbHAw8LV09XX2d3Mzsa0mZGMhYmAfWtvaGhlZWd4cW5seHh8cm5rZ1paWl1kYWVUT1NVV1laWFdfZGhucHd/iYqXmJyipK+vr7SppKafnp6imZqalZ2XiYWEhn5+f355e3FsaWJfYV5iXVxPUE5OTU1UW2xnbnB1c3R6eX+Af4F8eHd5eXl+i5ifoqivsLaysrW4sbW4tKytqaeblpeTlZeVkYiHiIB7fHtzdm1kX15XUVFSTlBNTEtKTlNZXWNjZmRmbXB2eX+BipKZo6ipr7W6t7q+uLO2tbCuqaminJeWj4qNi4yEhISAe314eXRydnd5dmxlX1RVT05GRkBCPDo6PTw+QUJDSU9XX2xyeH18iYqTl5yYnKKeoKWjpKCgoqGkqquur6+toqGhnpyYmJSWlZaSkpGVlI+Ni4F5eG9qa2NcXFNPT05KR0ZFTk9bW2BkbXV2f4SMipCRkZSWl5WWl56dmJeZnaClqqqnqaSknaGjoKSmoqCcmpOTjYiEgn5+fXp1cm9wb2ZiYVpbVFBPSUhLSUlNTlVcYmdudnd5f4iIio6RkY6MjY+Mi5GWmJmdmZqUmJugn56foKCeoKCclJGQjouEg4B9eHFyb2trZltbWVdYVlhYWFVSU1VaX2BjaG9xcHN3eHh8gIKFhoeIhIiLj5CPjo2LjImKjpGRlpeco6OkoqWoq62ysa+vqqmloZyXlZGHhYJ8enRzc3JubHBuamlnZ2ZlYmZhZGVjaWprcXV4eoGFhYeDgH16enx4dHd5enx7ent/hoiGjIyQlZiepKKjpqeno6KblZGPjIeEgnp3cm5wbmxqZmNgYGBhYmNiY2FgX2NlZmdmY2JjYWFiZWZnaWxucXR2eHp7fH+ChYmNj5CSlZqeoKOpp6qrqampqaqopKCfmpaVlZOQkI6OjIuIiISAgIJ/endycW1qZmNjY2NhYmRkZGVtcXJyc3BxcXV6eHp+gYKEhYeIiYyNj5KVmZycoZ6go6Kkp6anpKOjn5+emZaSj4yIhYeGh4SFhIWEgoGBfXx3c2xmZ2RgW1tVVk9NTEtMS05QVFdaWl9gZGhtcXd7fYGDh4eJi5COkZOTlpaZmp6gnJybmpmZmJiYl5eTlZKOj4+Nj46Oj42MiYmDgoJ+fHl4c3BtamhnZWVkZGJgXFteYF9dXV5dX2FkZ2xudXp+hIaNkJOWm52dnqGjpaOkpaWjop+enJmXlJKSk5OSkJKUlZOSkZCMiYWBfXt4eHJubWtqaGlpZ2RlYGFhX1xaW1tdXl5iZ2pvc3N0ent+hoiLjYyMjo+RjpCRkJKSk46NkJSUl5WYm5ufnp6cmZeUlJGMi4WBfHh4dHBvbmtnZWNkZWZpaWhraWhpbG9sa2lpZ2pramxucXN2e4CDgYOCgYCBg4KEhoeJiIqNjo+QlJabm5yeoqOjpaOmpaWmo6Ghn56Zl5GQkI6Pj4yMiYWCf3t3c25qaGRiYWBdX15fXmJfYGFhY2BiYWJkZmdoZ2pqa21zdXZ6fYGEiIuOkJGVl5qbnZ2en5+dnZ+foaKio6KjoKChoJ6dmpSPjIeFhYSDgX57eHRxcW1rbGlnZWVlYVxaWVdWWFdVVVRWV1daXWJkZmpucXV5e36BgoSGiI2Sl5manaGjpqiqra6vs7S4uri4trKvq6ehnZeRjIaCfXl5d3Nwb2xpaGZkYV5dXFpXVVNQUE5OUE9RU1hdY2dscHF1eHyChYeJjZCTlZWYmZmamp2foqSmpqWlo6GgoJ2cmZeXlZWSkI6MiIaEhIF/fHp5dnNycG9sbGppaWdlZGNjYWBfYF9gY2NmaGhoa21vcHBxcXFycnN2dnd6foCDhYmKjY+RlpianqCgnZ6dnZ2en6ChoJ+enZ+fn5ybm5eVk5GQjYuHhYF9enh0cnBtbW1ubm9vbmxsa2tqa2lpZ2VkYmRkY2VmaGhoaGptcHN3eXx+gICEhoeIiYyNjpCTlpiYnJ6fo6OkpaanpKWko6Kgn52ZlpGPjYmGg4KAfXx6d3dzcG5samhlZGNkYmRjYWFfX2BiZGVlZ2dpamttbm1ub29wcXJ0d3l8f4SKjZGTlZeZnJ+ip6isra6vsK+urauqqKWjoJ6ZlJGMiISAe3h1cG5raWZlY2JiYWBgYWJhYWBfX15fYF9fX15fYGBfYWRoam1vcnV4fICFio6SlZicnaCio6Sjo6OioZ+enJucm5qYl5aUk5KQjouKiIWDgoKAf317enh1c3NxbmxraWhnZWRlZWZmZ2ZoampsbW5wcXR1d3l+gYOEh4iKi4yNjo2MjYuLi4uIh4aHhoiIiIiJiYqJi42Njo6Pjo2Li4qLjIyMjI2MioqJiIeFhYSEgoF/f359fX1+f35/fnx7e3t5dXVzcnJxbmxra2lnaWlpamppaGloZ2hrbW5ydXZ5fH6BhIaJio2PkZOUlpaYmZubnZycm5uamZqZmZqamZiXlJSSkZCNiYaDf3x3dXNxb21raGdmY2NiYF9dXFxcW1xdX2BjZGZoa25ydnl8f4OHiouNkJCSk5SWlpeYmpqbnZycm5ydnp6dnpyamZaVk5ORjoyIhoOBf358end2c3Bta2lnZ2ZmZmVjZWVmaGhpamxwcHFzc3R1dnl7fX9/f4CAgYKDhYaGhoaIh4eIiIiIiIqLi4yOjY6PkJCRkZCQkZGQkJGQkJGRj4+NjIqIh4eEgoB+fn18eXh4dnNyb21samhmZGRlZWZmZ2hnaWhqbG9yc3R1dnd4eHl8fn+AgIGCg4SFh4mLjY+Sk5aYmZqam5qampqYmJaUlJOSkpCPj4yMi4qKioiGhIOEg4OCgoB/fXp3dnRzcXBubWxqaGdmZmZlZWVmZmZoaGlqa21vcnN1dnd4enp8foGChIWIioqLjI2QkJKSk5OVlpaYl5aZmpudnp2cnJuZmJeWk5GOi4iEgoB+fHp4dXNxcG5samloZ2ZlZGRjY2JgYGFhYWFiY2RlZ2hrbXBycnR3en1/goSHiYqOjpCTlZeYmZudnaChoqOjpKOioZ6cm5mXlJOSkY+Ni4qJiIWDgoB/fHp4dHFwbm1raGZlZGNiZGNjZWVmZmdoamxtbm9xcXJzdXd3ent+f4GChIWGh4mKjI6PkZGSk5OUlJSVlJSTkpGQj46NjIuLioqJh4eGhoWFhYSCgoGAf399e3p5eXl5eXh3d3Z2dnV0dHRzc3Nzc3Nyc3NzdHR1dnd5ent9fn9/gIGCg4SFhYaFhoeHh4eIh4eIiIiIiIeHh4iHh4eGhoWFhYWFhIODgoKBgYGAgH9/f35+fX19fX19fX19fn5+fn5+f39/f39/f4CAgICAgA==',
]

# ---------------------------------------------------------------------
# 1. Parser MIDI (formatos 0/1, running status, sustain, tempo map)
# ---------------------------------------------------------------------


def _vlq(data, pos):
    val = 0
    while True:
        b = data[pos]
        pos += 1
        val = (val << 7) | (b & 0x7F)
        if not b & 0x80:
            return val, pos


def parse_midi(path):
    data = open(path, 'rb').read()
    if data[:4] != b'MThd':
        raise ValueError('não é um arquivo MIDI (sem MThd)')
    hlen = struct.unpack('>I', data[4:8])[0]
    fmt, ntrks, division = struct.unpack('>HHH', data[8:14])
    pos = 8 + hlen
    if division & 0x8000:
        # SMPTE: ticks por segundo; converte p/ PPQ fictício de 480
        fps = 256 - (division >> 8)
        tpf = division & 0xFF
        ppq = 480
        smpte_tps = fps * tpf
    else:
        ppq = division
        smpte_tps = None

    notes = []            # dicts de nota (melódicas e bateria)
    tempo_events = []     # (tick, microssegundos por beat)
    time_sigs = []        # (tick, numerador, denominador)
    track_names = {}      # índice da trilha -> nome
    track_channels = defaultdict(set)
    pitch_bend_count = Counter()
    pitch_bend_range = {}
    pan_values = defaultdict(set)
    mod_count = Counter()
    sysex_count = 0
    sustain_held = 0
    max_tick = 0

    for trk in range(ntrks):
        if data[pos:pos + 4] != b'MTrk':
            raise ValueError('trilha %d sem MTrk' % trk)
        tlen = struct.unpack('>I', data[pos + 4:pos + 8])[0]
        pos += 8
        end = pos + tlen
        tick = 0
        running = None
        # estado por canal
        state = {}
        open_notes = defaultdict(list)   # (canal, pitch) -> [nota]
        held = defaultdict(list)         # canal -> notas seguradas

        def st(ch):
            if ch not in state:
                state[ch] = dict(program=0, bank_msb=0, bank_lsb=0,
                                 cc7=100, cc11=127, cc10=64, pedal=False)
            return state[ch]

        def close_note(ch, pitch, at_tick):
            lst = open_notes.get((ch, pitch))
            if not lst:
                return
            note = lst.pop(0)
            if st(ch)['pedal']:
                held[ch].append(note)
            else:
                note['end_tick'] = max(at_tick, note['start_tick'] + 1)

        while pos < end:
            delta, pos = _vlq(data, pos)
            tick += delta
            max_tick = max(max_tick, tick)
            b = data[pos]
            if b & 0x80:
                status = b
                pos += 1
                if status < 0xF0:
                    running = status
            else:
                if running is None:
                    raise ValueError('running status sem status anterior')
                status = running
            if status == 0xFF:  # meta
                mtype = data[pos]
                pos += 1
                mlen, pos = _vlq(data, pos)
                payload = data[pos:pos + mlen]
                pos += mlen
                running = None
                if mtype == 0x03:
                    track_names[trk] = payload.decode(
                        'utf-8', 'replace').strip()
                elif mtype == 0x51 and mlen == 3:
                    tempo_events.append(
                        (tick, int.from_bytes(payload, 'big')))
                elif mtype == 0x58 and mlen >= 2:
                    time_sigs.append((tick, payload[0], 2 ** payload[1]))
                elif mtype == 0x2F:
                    break
            elif status in (0xF0, 0xF7):  # SysEx (ex.: XG)
                slen, pos = _vlq(data, pos)
                pos += slen
                sysex_count += 1
                running = None
            elif status >= 0xF0:
                # mensagens de sistema raras em arquivo: ignora
                running = None
            else:
                hi, ch = status & 0xF0, status & 0x0F
                track_channels[trk].add(ch)
                if hi in (0xC0, 0xD0):
                    d1 = data[pos]
                    pos += 1
                    if hi == 0xC0:
                        st(ch)['program'] = d1
                else:
                    d1, d2 = data[pos], data[pos + 1]
                    pos += 2
                    if hi == 0x90 and d2 > 0:
                        s = st(ch)
                        # retrigger de nota segurada pelo pedal: fecha
                        for h in list(held[ch]):
                            if h['pitch'] == d1 and 'end_tick' not in h:
                                h['end_tick'] = max(tick,
                                                    h['start_tick'] + 1)
                                held[ch].remove(h)
                        note = dict(
                            channel=ch, pitch=d1, velocity=d2,
                            start_tick=tick, track=trk,
                            program=s['program'], bank_msb=s['bank_msb'],
                            bank_lsb=s['bank_lsb'], cc7=s['cc7'],
                            cc11=s['cc11'], pan=s['cc10'])
                        notes.append(note)
                        open_notes[(ch, d1)].append(note)
                    elif hi == 0x80 or (hi == 0x90 and d2 == 0):
                        close_note(ch, d1, tick)
                    elif hi == 0xB0:
                        s = st(ch)
                        if d1 == 0:
                            s['bank_msb'] = d2
                        elif d1 == 32:
                            s['bank_lsb'] = d2
                        elif d1 == 7:
                            s['cc7'] = d2
                        elif d1 == 11:
                            s['cc11'] = d2
                        elif d1 == 10:
                            s['cc10'] = d2
                            pan_values[ch].add(d2)
                        elif d1 == 1:
                            mod_count[ch] += 1
                        elif d1 == 64:
                            if d2 >= 64:
                                s['pedal'] = True
                            else:
                                s['pedal'] = False
                                for h in held[ch]:
                                    if 'end_tick' not in h:
                                        h['end_tick'] = max(
                                            tick, h['start_tick'] + 1)
                                        sustain_held += 1
                                held[ch] = []
                    elif hi == 0xE0:
                        pitch_bend_count[ch] += 1
                        val = (d2 << 7) | d1
                        lo, hi_v = pitch_bend_range.get(ch, (8192, 8192))
                        pitch_bend_range[ch] = (min(lo, val),
                                                max(hi_v, val))
        # fecha notas abertas no fim da trilha
        for lst in open_notes.values():
            for note in lst:
                note.setdefault('end_tick', max(tick,
                                                note['start_tick'] + 1))
        for lst in held.values():
            for note in lst:
                if 'end_tick' not in note:
                    note['end_tick'] = max(tick, note['start_tick'] + 1)
                    sustain_held += 1
        pos = end

    notes.sort(key=lambda n: (n['start_tick'], n['channel'], n['pitch']))
    if smpte_tps:
        # reescala ticks SMPTE -> ticks PPQ assumindo 120 BPM base
        scale = ppq * 2.0 / smpte_tps
        for n in notes:
            n['start_tick'] = int(round(n['start_tick'] * scale))
            n['end_tick'] = int(round(n['end_tick'] * scale))
        max_tick = int(round(max_tick * scale))
        tempo_events = [(int(round(t * scale)), us)
                        for t, us in tempo_events]

    # tempo dominante (ponderado por ticks) + duração real
    if not tempo_events:
        tempo_events = [(0, 500000)]
    tempo_events.sort()
    weight = Counter()
    for i, (t, us) in enumerate(tempo_events):
        nxt = tempo_events[i + 1][0] if i + 1 < len(tempo_events) \
            else max_tick
        weight[us] += max(0, nxt - t)
    dominant_us = weight.most_common(1)[0][0]
    duration_sec = 0.0
    for i, (t, us) in enumerate(tempo_events):
        nxt = tempo_events[i + 1][0] if i + 1 < len(tempo_events) \
            else max_tick
        duration_sec += max(0, nxt - t) / ppq * us / 1e6
    time_sig = time_sigs[0][1:] if time_sigs else (4, 4)
    return dict(
        format=fmt, ppq=ppq, notes=notes, max_tick=max_tick,
        tempo_events=tempo_events, dominant_us=dominant_us,
        bpm=60e6 / dominant_us, duration_sec=duration_sec,
        time_sig=time_sig, time_sigs=time_sigs,
        track_names=track_names, track_channels=dict(track_channels),
        pitch_bend_count=dict(pitch_bend_count),
        pitch_bend_range=pitch_bend_range,
        pan_values={k: sorted(v) for k, v in pan_values.items()},
        mod_count=dict(mod_count), sysex_count=sysex_count,
        sustain_held=sustain_held)


# ---------------------------------------------------------------------
# 2. Timbres: programa GM/XG -> família -> patch FM de 4 operadores
# ---------------------------------------------------------------------
# (algoritmo, feedback, [(dt, mult, tl, ar, dr, d2r, sl, rr) op1..op4])
# TL menor = mais alto. Base reaproveitada dos patches já validados
# de escritor .fur anterior do autor; famílias novas criadas aqui:
# piano, e-piano, órgão, guitarra limpa, brass, reed/sax, flauta,
# sino, coro.
PATCHES = {
    'lead': (4, 5, [(1, 1, 12, 31, 9, 2, 1, 6), (1, 1, 0, 31, 8, 2, 1, 6),
                    (2, 2, 18, 31, 10, 2, 1, 6), (1, 1, 4, 31, 9, 2, 1, 6)]),
    'lead_soft': (4, 2, [(1, 1, 22, 28, 12, 5, 3, 8), (1, 1, 8, 28, 11, 5, 3, 8),
                         (2, 2, 28, 28, 12, 5, 3, 8), (1, 1, 12, 28, 11, 5, 3, 8)]),
    'pad': (6, 2, [(1, 1, 25, 13, 6, 0, 0, 7), (1, 1, 23, 13, 6, 0, 0, 7),
                   (5, 2, 30, 12, 6, 0, 0, 7), (5, 3, 30, 12, 6, 0, 0, 7)]),
    'cordas': (5, 1, [(1, 1, 22, 17, 6, 0, 0, 7), (1, 1, 20, 17, 6, 0, 0, 7),
                      (5, 2, 27, 15, 6, 0, 0, 7), (5, 1, 23, 15, 6, 0, 0, 7)]),
    # dist: 2 carriers (alg 4) com feedback alto — o patch antigo
    # (alg 0, 1 carrier TL18) era fino e a guitarra base sumia na
    # mix mesmo alocada em FM (feedback do ouvido, Oversoul).
    'dist': (4, 7, [(1, 1, 10, 31, 8, 2, 1, 6), (1, 1, 0, 31, 7, 2, 1, 6),
                    (2, 3, 18, 31, 9, 2, 1, 6), (1, 1, 5, 31, 7, 2, 1, 6)]),
    # solo de guitarra: dist que corta — carriers no teto,
    # modulador mult 2 forte p/ harmônicos de distorção reais.
    # fundamental forte (modulador mult 2) + harmônicos de
    # distorção; modulador mult 3/5 forte afinou o solo e derrubou
    # a banda 250-1000 Hz em 5 dB no stem (medido 29/12/2026)
    'solo_dist': (4, 7, [(1, 2, 4, 31, 8, 2, 1, 6),
                         (1, 1, 0, 31, 7, 2, 1, 6),
                         (2, 3, 10, 31, 9, 2, 1, 6),
                         (1, 1, 0, 31, 7, 2, 1, 6)]),
    'muted': (4, 2, [(1, 1, 20, 31, 16, 10, 5, 8), (1, 1, 20, 31, 15, 9, 5, 8),
                     (3, 3, 29, 31, 16, 10, 5, 8), (1, 1, 26, 31, 15, 9, 5, 8)]),
    'baixo': (4, 4, [(1, 1, 14, 31, 9, 1, 0, 6), (1, 1, 8, 31, 8, 1, 0, 6),
                     (0, 0, 16, 31, 10, 1, 0, 6), (1, 1, 13, 31, 9, 1, 0, 6)]),
    'baixo_synth': (4, 3, [(1, 1, 18, 31, 10, 1, 0, 6), (1, 1, 12, 31, 9, 1, 0, 6),
                           (0, 0, 10, 31, 11, 1, 0, 6), (1, 1, 18, 31, 10, 1, 0, 6)]),
    'harpa': (4, 1, [(1, 1, 20, 31, 13, 8, 4, 8), (1, 1, 13, 31, 12, 7, 4, 8),
                     (2, 2, 27, 31, 13, 8, 4, 8), (1, 1, 19, 31, 12, 7, 4, 8)]),
    'piano': (4, 3, [(1, 1, 14, 31, 14, 6, 5, 7), (1, 1, 4, 31, 12, 5, 4, 7),
                     (2, 2, 22, 31, 16, 8, 5, 7), (1, 1, 8, 31, 13, 6, 4, 7)]),
    'epiano': (5, 2, [(1, 1, 20, 31, 12, 6, 4, 7), (1, 1, 8, 31, 10, 5, 3, 7),
                      (5, 2, 28, 31, 14, 8, 5, 7), (5, 1, 14, 31, 11, 6, 4, 7)]),
    'orgao': (7, 0, [(1, 1, 18, 31, 4, 0, 0, 6), (1, 2, 24, 31, 4, 0, 0, 6),
                     (1, 3, 30, 31, 4, 0, 0, 6), (1, 4, 36, 31, 4, 0, 0, 6)]),
    'guitarra_limpa': (4, 2, [(1, 1, 16, 31, 13, 7, 4, 7), (1, 1, 6, 31, 11, 6, 4, 7),
                              (2, 2, 26, 31, 15, 9, 5, 7), (1, 1, 12, 31, 12, 7, 4, 7)]),
    'brass': (4, 3, [(1, 1, 16, 24, 8, 2, 1, 6), (1, 1, 6, 24, 7, 2, 1, 6),
                     (2, 2, 24, 22, 9, 2, 1, 6), (1, 1, 10, 24, 8, 2, 1, 6)]),
    'reed': (4, 3, [(1, 1, 18, 26, 8, 3, 1, 6), (1, 1, 6, 26, 7, 3, 1, 6),
                    (3, 3, 30, 24, 10, 4, 2, 6), (1, 1, 10, 26, 8, 3, 1, 6)]),
    'flauta': (4, 1, [(1, 1, 30, 24, 8, 4, 2, 7), (1, 1, 8, 24, 7, 4, 2, 7),
                      (2, 2, 38, 24, 10, 5, 3, 7), (1, 1, 12, 24, 8, 4, 2, 7)]),
    'sino': (4, 2, [(1, 3, 18, 31, 10, 7, 5, 8), (1, 1, 6, 31, 9, 6, 4, 8),
                    (1, 5, 30, 31, 12, 9, 6, 8), (1, 1, 12, 31, 10, 7, 5, 8)]),
    'coro': (6, 1, [(1, 1, 26, 14, 6, 1, 0, 7), (1, 1, 24, 14, 6, 1, 0, 7),
                    (5, 2, 32, 12, 6, 1, 0, 7), (5, 3, 34, 12, 6, 1, 0, 7)]),
    # subfamílias (pedido de uso real: todos os
    # instrumentos bem traduzidos, nenhum patch genérico errado)
    'cravo': (4, 2, [(1, 1, 16, 31, 18, 12, 6, 8), (1, 1, 6, 31, 16, 10, 5, 8),
                     (2, 2, 24, 31, 18, 12, 6, 8), (1, 1, 10, 31, 16, 10, 5, 8)]),
    'clav': (4, 3, [(1, 1, 18, 31, 20, 14, 7, 9), (1, 1, 4, 31, 18, 12, 6, 9),
                    (3, 3, 28, 31, 20, 14, 7, 9), (1, 1, 12, 31, 18, 12, 6, 9)]),
    'celesta': (4, 1, [(1, 2, 24, 31, 10, 7, 5, 8), (1, 1, 10, 31, 9, 6, 4, 8),
                       (1, 4, 34, 31, 12, 9, 6, 8), (1, 1, 16, 31, 10, 7, 5, 8)]),
    'marimba': (4, 2, [(1, 1, 20, 31, 16, 11, 7, 8), (1, 1, 8, 31, 14, 9, 6, 8),
                       (1, 4, 32, 31, 16, 11, 7, 8), (1, 1, 14, 31, 14, 9, 6, 8)]),
    'orgao_hammond': (7, 0, [(1, 1, 16, 31, 6, 0, 0, 6), (1, 2, 22, 31, 6, 0, 0, 6),
                             (1, 3, 28, 31, 6, 0, 0, 6), (1, 4, 34, 31, 6, 0, 0, 6)]),
    'orgao_igreja': (7, 0, [(1, 1, 18, 22, 4, 0, 0, 5), (1, 2, 24, 22, 4, 0, 0, 5),
                            (1, 1, 20, 22, 4, 0, 0, 5), (1, 3, 32, 22, 4, 0, 0, 5)]),
    'acordeao': (5, 2, [(1, 1, 20, 20, 6, 1, 0, 6), (1, 1, 18, 20, 6, 1, 0, 6),
                        (5, 2, 26, 20, 6, 1, 0, 6), (5, 2, 28, 20, 6, 1, 0, 6)]),
    'violao': (4, 2, [(1, 1, 18, 31, 14, 8, 5, 7), (1, 1, 8, 31, 12, 7, 4, 7),
                      (2, 2, 28, 31, 15, 9, 5, 7), (1, 1, 14, 31, 13, 7, 4, 7)]),
    'baixo_acustico': (4, 3, [(1, 1, 16, 31, 11, 4, 2, 6), (1, 1, 8, 31, 10, 3, 1, 6),
                              (0, 0, 20, 31, 12, 4, 2, 6), (1, 1, 15, 31, 11, 4, 2, 6)]),
    'baixo_eletrico': (4, 4, [(1, 1, 13, 31, 9, 1, 0, 6), (1, 1, 7, 31, 8, 1, 0, 6),
                              (0, 0, 15, 31, 10, 1, 0, 6), (1, 1, 12, 31, 9, 1, 0, 6)]),
    'cordas_solo': (4, 2, [(1, 1, 20, 24, 7, 2, 1, 6), (1, 1, 8, 24, 6, 2, 1, 6),
                           (2, 2, 30, 24, 8, 2, 1, 6), (1, 1, 13, 24, 7, 2, 1, 6)]),
    'cordas_ensemble': (5, 1, [(1, 1, 24, 15, 6, 0, 0, 7), (1, 1, 22, 15, 6, 0, 0, 7),
                               (5, 2, 29, 13, 6, 0, 0, 7), (5, 1, 25, 13, 6, 0, 0, 7)]),
    'pizzicato': (4, 2, [(1, 1, 18, 31, 18, 12, 7, 8), (1, 1, 8, 31, 16, 10, 6, 8),
                         (2, 2, 28, 31, 18, 12, 7, 8), (1, 1, 14, 31, 16, 10, 6, 8)]),
    'trompete': (4, 4, [(1, 1, 14, 26, 9, 2, 1, 6), (1, 1, 4, 26, 8, 2, 1, 6),
                        (2, 2, 22, 24, 10, 2, 1, 6), (1, 1, 9, 26, 9, 2, 1, 6)]),
    'trombone': (4, 3, [(1, 1, 16, 22, 8, 2, 1, 6), (1, 1, 6, 22, 7, 2, 1, 6),
                        (2, 2, 26, 20, 9, 2, 1, 6), (1, 1, 11, 22, 8, 2, 1, 6)]),
    'sax': (4, 3, [(1, 1, 17, 26, 8, 3, 1, 6), (1, 1, 5, 26, 7, 3, 1, 6),
                   (3, 3, 29, 24, 10, 4, 2, 6), (1, 1, 10, 26, 8, 3, 1, 6)]),
    'clarinete': (4, 1, [(1, 1, 24, 26, 8, 3, 1, 6), (1, 1, 8, 26, 7, 3, 1, 6),
                         (1, 3, 36, 24, 10, 4, 2, 6), (1, 1, 13, 26, 8, 3, 1, 6)]),
    'percussivo': (4, 3, [(1, 2, 20, 31, 18, 13, 8, 9), (1, 1, 8, 31, 16, 11, 7, 9),
                          (1, 5, 30, 31, 18, 13, 8, 9), (1, 1, 15, 31, 16, 11, 7, 9)]),
    'etnico': (4, 2, [(1, 1, 20, 28, 10, 6, 4, 7), (1, 1, 9, 28, 9, 5, 3, 7),
                      (2, 2, 30, 28, 11, 7, 4, 7), (1, 1, 15, 28, 10, 6, 4, 7)]),
    'kick_fm': (4, 2, [(1, 1, 10, 31, 22, 15, 15, 12),
                       (1, 1, 0, 31, 20, 14, 15, 12),
                       (1, 2, 26, 31, 24, 15, 15, 12),
                       (1, 1, 6, 31, 20, 14, 15, 12)]),
    'fx_synth': (6, 3, [(1, 1, 24, 16, 8, 3, 2, 7), (1, 1, 22, 16, 8, 3, 2, 7),
                        (5, 3, 30, 16, 8, 3, 2, 7), (5, 2, 32, 16, 8, 3, 2, 7)]),
}


# ---------------------------------------------------------------------
# 2b. Patches personalizados: SysEx DX7 e instrumentos ripados
# (.fui/.opm/.tfi/.dmp). Ideia: a pessoa traz o timbre que quer
# (--patch/--patch-familia/--patches) em vez do patch interno da
# familia. Sem patch pedido, nada muda (regressao bit a bit).
# GenMDM SysEx e .wopn/.vgi/.y12 ficaram de fora por ora.
# ---------------------------------------------------------------------


class PatchError(Exception):
    pass


def _clamp(v, lo, hi):
    return max(lo, min(hi, int(round(v))))


# ------------------------------------------------------------------
# DX7 SysEx: 6 operadores -> 4 (tradução, não identidade)
# ------------------------------------------------------------------
# Carriers por algoritmo DX7 (1-32). A conversão preserva PARES
# modulador->carrier: o caráter FM mora no par (ex.: o tine de
# 14x do E.PIANO 1 é o par OP2->OP1; guardar só carriers + um
# modulador qualquer apaga o ataque e sobra um timbre estranho).
_DX7_CARRIERS = {
    1: (1, 3), 2: (1, 3), 3: (1, 4), 4: (1, 4), 5: (1, 3, 5),
    6: (1, 3, 5), 7: (1, 3), 8: (1, 3), 9: (1, 3), 10: (1, 4),
    11: (1, 4), 12: (1, 3), 13: (1, 3), 14: (1, 3), 15: (1, 3),
    16: (1,), 17: (1,), 18: (1,), 19: (1, 4, 5), 20: (1, 2, 4),
    21: (1, 2, 4, 5), 22: (1, 3, 4, 5), 23: (1, 2, 4, 5),
    24: (1, 2, 3, 4, 5), 25: (1, 2, 3, 4, 5), 26: (1, 2, 3),
    27: (1, 2, 3), 28: (1, 3, 6), 29: (1, 2, 3, 5),
    30: (1, 2, 3, 6), 31: (1, 2, 3, 4, 5),
    32: (1, 2, 3, 4, 5, 6),
}


def _dx7_op_packed(b):
    """17 bytes VMEM -> dict do operador."""
    return dict(
        rates=list(b[0:4]), levels=list(b[4:8]),
        bp=b[8], ld=b[9], rd=b[10],
        lc=b[11] & 3, rc=(b[11] >> 2) & 3,
        rs=b[12] & 7, detune=(b[12] >> 3) & 15,
        ams=b[13] & 3, kvs=(b[13] >> 2) & 7,
        out=b[14], mode=b[15] & 1, coarse=(b[15] >> 1) & 31,
        fine=b[16])


def _dx7_op_unpacked(b):
    """21 bytes VCED -> dict do operador."""
    return dict(
        rates=list(b[0:4]), levels=list(b[4:8]),
        bp=b[8], ld=b[9], rd=b[10], lc=b[11], rc=b[12],
        rs=b[13], ams=b[14], kvs=b[15], out=b[16], mode=b[17],
        coarse=b[18], fine=b[19], detune=b[20])


def _dx7_voices(data):
    """Extrai vozes (ops op1..op6, alg, fb, nome) de um .syx DX7.
    Aceita banco VMEM (32 vozes), voz única VCED e os payloads crus
    de 4096/155/128 bytes."""
    msgs = []
    i = 0
    while i < len(data):
        if data[i] == 0xF0:
            j = data.find(b'\xF7', i)
            if j < 0:
                break
            msgs.append(data[i:j + 1])
            i = j + 1
        else:
            i += 1
    voices = []
    for m in msgs:
        if len(m) < 8 or m[1] != 0x43:
            continue
        fmt = m[3]
        count = (m[4] << 7) | m[5]
        payload = m[6:6 + count]
        if fmt == 0x09 and len(payload) >= 4096:
            for v in range(32):
                voices.append(_dx7_packed_voice(
                    payload[v * 128:(v + 1) * 128]))
        elif fmt == 0x00 and len(payload) >= 155:
            voices.append(_dx7_unpacked_voice(payload[:155]))
    if not voices:
        if len(data) >= 4096 and len(data) % 128 == 0:
            for v in range(len(data) // 128):
                voices.append(_dx7_packed_voice(
                    data[v * 128:(v + 1) * 128]))
        elif len(data) == 155:
            voices.append(_dx7_unpacked_voice(data))
        elif len(data) == 128:
            voices.append(_dx7_packed_voice(data))
    if not voices:
        raise PatchError('nenhuma voz DX7 encontrada no SysEx '
                         '(esperado banco VMEM ou voz VCED Yamaha)')
    return voices


def _dx7_packed_voice(b):
    ops = [_dx7_op_packed(b[i * 17:(i + 1) * 17]) for i in range(6)]
    ops.reverse()  # arquivo guarda OP6..OP1
    nome = ' '.join(bytes(b[118:128]).decode('ascii', 'replace').split())
    return dict(ops=ops, alg=(b[110] & 31) + 1, fb=b[111] & 7,
                nome=nome or 'DX7')


def _dx7_unpacked_voice(b):
    ops = [_dx7_op_unpacked(b[i * 21:(i + 1) * 21])
           for i in range(6)]
    ops.reverse()
    nome = ' '.join(bytes(b[145:155]).decode('ascii', 'replace').split())
    return dict(ops=ops, alg=(b[134] & 31) + 1, fb=b[135] & 7,
                nome=nome or 'DX7')


def _dx7_env(op, carrier, tl_ref, n_car=3):
    """Envelope/nível DX7 (0-99) -> parâmetros YM2612.

    Escalas calibradas renderizando notas e medindo contra demo
    de referência do E.PIANO 1: o TL de modulador antigo
    ((99-out)*1,05) deixava modulador de corpo (out 93) com
    TL 6, índice de modulação áspero demais no YM2612; a escala
    nova tem piso e inclinação menor. Carrier compensa o nº de
    carriers mantidos (2 carriers soam ~6 dB abaixo de 3)."""
    r, l = op['rates'], op['levels']
    if carrier:
        base = {1: 4, 2: 5, 3: 10, 4: 14}.get(n_car, 10)
        tl = _clamp(base + (tl_ref - op["out"]) * 1.2, 0, 90)
    else:
        tl = _clamp(18 + (99 - op['out']) * 0.85, 0, 110)
    ar = _clamp(31 * (r[0] / 99.0) ** 0.65, 1, 31) if l[0] > 0 \
        else _clamp(31 * (r[1] / 99.0) ** 0.65, 1, 31)
    dr = _clamp(31 * (r[1] / 99.0) ** 0.8, 0, 31)
    d2r = _clamp(31 * (r[2] / 99.0) ** 0.9, 0, 31)
    if l[2] >= 70:
        d2r = 0  # L3 alto = sustain no DX7; D2R mataria a nota
    elif l[2] >= 40:
        d2r = _clamp(d2r * (70 - l[2]) / 30.0, 0, 31)
    # SL pelo meio do caminho L2->L3 quando o envelope decai:
    # L3=0 com R3 lento é decaimento gradual no DX7, não corte
    # p/ silêncio no fim do DR como SL=15 fazia no YM2612
    nivel_sl = (l[1] + l[2]) / 2.0 if l[2] < l[1] else l[2]
    sl = _clamp((99 - nivel_sl) * 15 / 99.0, 0, 15)
    rr = _clamp(15 * (r[3] / 99.0) ** 0.8, 1, 15)
    if op['mode'] == 1:      # frequência fixa: vira mult 1
        mult = 1
    elif op['coarse'] == 0:
        mult = 0             # 0.5x
    else:
        mult = _clamp(op['coarse'], 1, 15)
    det = op['detune'] - 7   # -7..+7
    if op['fine'] >= 75:
        det += 1
    det = _clamp(det, -3, 3)
    dt = det if det >= 0 else 4 - det  # sinal+magnitude OPN
    return (dt, mult, tl, ar, dr, d2r, sl, rr)


def _dx7_carater_mod(op):
    """Quanto um modulador define o caráter (tine/ataque/brilho):
    razão alta, envelope que decai e nível de saída contam mais
    que nível sozinho."""
    pontos = op['out'] * 0.6
    if op['coarse'] >= 3:
        pontos += 35
    elif op['coarse'] == 2:
        pontos += 15
    if op['levels'][2] <= op['levels'][1] - 20:
        pontos += 25          # envelope de ataque que some
    if op['detune'] not in (6, 7, 8):
        pontos += 8           # desafinação = coro/movimento
    return pontos


def dx7_para_ym(voice):
    """Reduz 6 ops DX7 p/ 4 ops YM2612 preservando pares.

    Regra: cada carrier entra com o seu modulador direto
    (OPn+1, na numeração DX7) como unidade; pares são pontuados
    por nível do carrier + caráter do modulador (razão alta e
    envelope de ataque valem mais que nível). Estrutura alvo:
    2 pares -> YM alg 4; 1 par + 2 carriers -> alg 6;
    1 carrier com cadeia/ramificação -> alg 0/2; aditivo ->
    alg 7. Feedback DX7 é dividido por 2 (a escala do YM2612
    satura bem antes). Não é idêntico: LFO/pitch EG/level
    scaling não têm equivalente e são descartados."""
    ops = voice['ops']
    carriers = [i for i in _DX7_CARRIERS.get(voice['alg'], (1, 3))
                if ops[i - 1]['out'] > 0]
    if not carriers:
        carriers = [1]
    mods = [i for i in range(1, 7)
            if i not in _DX7_CARRIERS.get(voice['alg'], ())
            and ops[i - 1]['out'] > 0]

    def mod_direto(car):
        m = car + 1
        return m if m in mods else None

    # pares (modulador direto, carrier) pontuados
    pares = []
    for car in carriers:
        m = mod_direto(car)
        if m:
            pares.append((ops[car - 1]['out']
                          + _dx7_carater_mod(ops[m - 1]), m, car))
    pares.sort(reverse=True)
    fb = _clamp((voice['fb'] + 1) // 2, 0, 7)
    tl_ref = max(ops[i - 1]['out'] for i in carriers)

    def monta(alg, ordem):
        n_car = sum(1 for _, car in ordem if car)
        ym = [_dx7_env(ops[i - 1], car, tl_ref, n_car)
              for i, car in ordem]
        nota = ('DX7 alg %d -> YM alg %d; pares/ops mantidos %s '
                '(carriers %s); tradução 6->4 ops preservando '
                'pares modulador->carrier, não idêntico'
                % (voice['alg'], alg,
                   ','.join(str(i) for i, _ in ordem),
                   ','.join(str(i) for i, c in ordem if c)))
        return (alg, fb, ym), nota

    if len(carriers) >= 2 and len(pares) >= 2:
        # dois melhores pares: tine + corpo, como no E.PIANO 1
        (_, m1, c1), (_, m2, c2) = pares[0], pares[1]
        return monta(4, [(m1, False), (c1, True),
                         (m2, False), (c2, True)])
    if len(carriers) >= 3 and pares:
        _, m1, c1 = pares[0]
        outros = [c for c in carriers if c != c1][:2]
        return monta(6, [(m1, False), (c1, True)]
                     + [(c, True) for c in outros])
    if len(carriers) == 2 and pares:
        _, m1, c1 = pares[0]
        outro = [c for c in carriers if c != c1][0]
        # alg 6: par + carrier livre + carrier silencioso
        return monta(6, [(m1, False), (c1, True), (outro, True),
                         (outro, True)])
    if len(carriers) == 1:
        car = carriers[0]
        ordenados = sorted(mods,
                           key=lambda i: -_dx7_carater_mod(
                               ops[i - 1]))
        direto = mod_direto(car)
        if direto and direto in ordenados:
            ordenados.remove(direto)
            ordenados.insert(0, direto)
        sel = (ordenados + [6, 6, 6])[:3]
        if len(mods) >= 3 and any(ops[i - 1]['coarse'] >= 3
                                  for i in sel):
            # ramificação: dois moduladores no carrier (alg 2:
            # OP1->OP4 e OP2->OP3->OP4)
            return monta(2, [(sel[1], False), (sel[2], False),
                             (sel[0], False), (car, True)])
        return monta(0, [(sel[2], False), (sel[1], False),
                         (sel[0], False), (car, True)])
    # aditivo / sem par útil: 4 carriers mais fortes
    fortes = sorted(carriers,
                    key=lambda i: -ops[i - 1]['out'])[:4]
    while len(fortes) < 4:
        fortes.append(fortes[0])
    return monta(7, [(i, True) for i in fortes])


# ------------------------------------------------------------------
# Instrumentos ripados Mega Drive / FM 4 ops
# ------------------------------------------------------------------

def _op(dt, mult, tl, ar, dr, d2r, sl, rr, rs=0, ssg=0, am=0):
    return (_clamp(dt, 0, 7), _clamp(mult, 0, 15),
            _clamp(tl, 0, 127), _clamp(ar, 0, 31),
            _clamp(dr, 0, 31), _clamp(d2r, 0, 31),
            _clamp(sl, 0, 15), _clamp(rr, 0, 15),
            _clamp(rs, 0, 3), _clamp(ssg, 0, 15), _clamp(am, 0, 1))


def _ler_fui(data, nome_arquivo):
    if data[:4] != b'FINS' or len(data) < 8:
        raise PatchError('.fui sem magic FINS')
    ver, tipo = struct.unpack_from('<HH', data, 4)
    if tipo not in (1, 33):  # FM OPN / OPM
        raise PatchError('.fui tipo %d não é FM (OPN/OPM)' % tipo)
    pos = 8
    nome = os.path.splitext(nome_arquivo)[0]
    fm = None
    while pos + 4 <= len(data):
        code = data[pos:pos + 2]
        tam = struct.unpack_from('<H', data, pos + 2)[0]
        corpo = data[pos + 4:pos + 4 + tam]
        if code == b'NA':
            nome = corpo.split(b'\0')[0].decode('utf-8', 'replace') \
                or nome
        elif code == b'FM':
            fm = corpo
        elif code == b'EN':
            break
        pos += 4 + tam
    if not fm or len(fm) < 4 + 32:
        raise PatchError('.fui sem dados FM completos')
    alg = (fm[1] >> 4) & 7
    fb = fm[1] & 7
    ops = [None] * 4
    for k, idx in enumerate((0, 2, 1, 3)):  # ordem interna 1/3/2/4
        o = fm[4 + k * 8:4 + (k + 1) * 8]
        ops[idx] = _op(dt=(o[0] >> 4) & 7, mult=o[0] & 15,
                       tl=o[1] & 127, ar=o[2] & 31, dr=o[3] & 31,
                       d2r=o[4] & 31, sl=(o[5] >> 4) & 15,
                       rr=o[5] & 15, rs=(o[2] >> 6) & 3,
                       ssg=o[6] & 15, am=(o[3] >> 7) & 1)
    return [dict(nome=nome, patch=(alg, fb, ops),
                 nota='Furnace .fui v%d tipo %d' % (ver, tipo))]


def _ler_opm(data, nome_arquivo):
    texto = data.decode('latin-1')
    patches = []
    atual = None
    ordem = {'M1': 0, 'C1': 1, 'M2': 2, 'C2': 3}
    for linha in texto.splitlines():
        linha = linha.strip()
        if linha.startswith('@:'):
            resto = linha[2:].strip().split(None, 1)
            atual = dict(nome=(resto[1].strip() if len(resto) > 1
                               else 'OPM %s' % resto[0]),
                         alg=0, fb=0, ops=[None] * 4)
            patches.append(atual)
        elif atual is not None and linha.startswith('CH:'):
            v = [int(x) for x in linha[3:].split()]
            if len(v) >= 3:
                atual['fb'] = _clamp(v[1], 0, 7)
                atual['alg'] = _clamp(v[2], 0, 7)
        elif atual is not None and linha[:2] in ordem \
                and linha[2:3] == ':':
            v = [int(x) for x in linha[3:].split()]
            if len(v) < 11:
                continue
            ar, d1r, d2r, rr, d1l, tl, ks, mul, dt1, dt2, am = v[:11]
            # DT2 (grosso, só OPM) vira salto de mult quando != 0
            if dt2:
                mul = _clamp(mul * (1, 2, 3, 4)[_clamp(dt2, 0, 3)],
                             0, 15)
            atual['ops'][ordem[linha[:2]]] = _op(
                dt=dt1, mult=mul, tl=tl, ar=ar, dr=d1r,
                d2r=_clamp(d2r * 2, 0, 31), sl=d1l, rr=rr,
                rs=ks, am=am)
    out = []
    for p in patches:
        if all(p['ops']):
            out.append(dict(nome=p['nome'],
                            patch=(p['alg'], p['fb'], p['ops']),
                            nota='OPM/YM2151 (DT2 aproximado)'))
    if not out:
        raise PatchError('nenhum patch completo no .opm')
    return out


def _ler_tfi(data, nome_arquivo):
    if len(data) < 42:
        raise PatchError('.tfi menor que 42 bytes')
    alg, fb = data[0] & 7, data[1] & 7
    crus = []
    for k in range(4):
        o = data[2 + k * 10:2 + (k + 1) * 10]
        mul, dt, tl, rs, ar, dr, d2r, rr, sl, ssg = o
        crus.append(_op(dt, mul, tl, ar, dr, d2r, sl, rr,
                        rs=rs, ssg=ssg))
    ops = [crus[0], crus[2], crus[1], crus[3]]  # arquivo: 1/3/2/4
    nome = os.path.splitext(nome_arquivo)[0]
    return [dict(nome=nome, patch=(alg, fb, ops),
                 nota='TFM .tfi (42 bytes)')]


def _ler_dmp(data, nome_arquivo):
    if len(data) < 3:
        raise PatchError('.dmp curto demais')
    ver = data[0]
    if ver in (8, 9):
        modo = data[1]
        pos = 3
    elif ver == 11:
        sistema, modo = data[1], data[2]
        if sistema & 0x0F != 2:
            raise PatchError('.dmp sistema %d não é Genesis'
                             % sistema)
        pos = 3
    else:
        raise PatchError('.dmp versão %d não suportada '
                         '(8/9/11 Genesis FM)' % ver)
    if modo != 1:
        raise PatchError('.dmp não é instrumento FM')
    if len(data) < pos + 4 + 44:
        raise PatchError('.dmp FM truncado')
    _fms, fb, alg, _ams = data[pos:pos + 4]
    pos += 4
    crus = []
    for k in range(4):
        o = data[pos + k * 11:pos + (k + 1) * 11]
        mul, tl, ar, dr, sl, rr, am, rs, dt, d2r, ssg = o
        crus.append(_op(dt, mul, tl, ar, dr, d2r, sl, rr,
                        rs=rs, ssg=ssg, am=am))
    ops = [crus[0], crus[2], crus[1], crus[3]]  # arquivo: 1/3/2/4
    nome = os.path.splitext(nome_arquivo)[0]
    return [dict(nome=nome,
                 patch=(_clamp(alg, 0, 7), _clamp(fb, 0, 7), ops),
                 nota='DefleMask .dmp v%d Genesis' % ver)]


_LEITORES = {'.fui': _ler_fui, '.opm': _ler_opm,
             '.tfi': _ler_tfi, '.dmp': _ler_dmp}
EXTENSOES_PATCH = ('.syx', '.fui', '.opm', '.tfi', '.dmp')


def carregar_patches(caminho):
    """Arquivo de patch -> lista [{nome, patch, nota, origem}]."""
    ext = os.path.splitext(caminho)[1].lower()
    with open(caminho, 'rb') as f:
        data = f.read()
    nome_arquivo = os.path.basename(caminho)
    if ext == '.syx':
        out = []
        for v in _dx7_voices(data):
            patch, nota = dx7_para_ym(v)
            out.append(dict(nome=v['nome'], patch=patch, nota=nota))
    elif ext in _LEITORES:
        out = _LEITORES[ext](data, nome_arquivo)
    else:
        raise PatchError('extensão de patch não suportada: %s '
                         '(use %s)' % (ext, '/'.join(
                             EXTENSOES_PATCH)))
    for p in out:
        p['origem'] = nome_arquivo
    return out


def escolher_patch(caminho, seletor=None):
    """Um patch do arquivo: por nome (sem caixa) ou número 1..N.
    Sem seletor: o primeiro; banco com vários exige seletor ou
    usa o primeiro e avisa na nota."""
    patches = carregar_patches(caminho)
    if seletor is None:
        p = patches[0]
        if len(patches) > 1:
            p = dict(p)
            p['nota'] += ('; banco com %d patches, usado o 1º '
                          '(%s) — selecione com :nome ou :número'
                          % (len(patches), p['nome']))
        return p
    if seletor.isdigit():
        idx = int(seletor) - 1
        if not 0 <= idx < len(patches):
            raise PatchError('patch nº %s fora do banco '
                             '(1..%d) em %s'
                             % (seletor, len(patches), caminho))
        return patches[idx]
    alvo = ' '.join(seletor.split()).lower()
    for p in patches:
        if p['nome'].strip().lower() == alvo:
            return p
    for p in patches:
        if alvo in p['nome'].strip().lower():
            return p
    raise PatchError('patch "%s" não encontrado em %s (tem: %s)'
                     % (seletor, caminho,
                        ', '.join(p['nome'] for p in patches[:12])))


def parse_espec(espec):
    """'arquivo.syx:E.PIANO 1' / 'arquivo.syx:7' / 'arquivo.tfi'
    -> (caminho, seletor|None). O separador é o último ':' que não
    seja drive do Windows (C:\\...)."""
    if os.path.exists(espec):
        return espec, None
    if ':' in espec:
        caminho, seletor = espec.rsplit(':', 1)
        if os.path.exists(caminho) and seletor:
            return caminho, seletor
    return espec, None


PATCHES_CUSTOM = {}
PATCH_POR_FUNCAO = {}
PATCH_POR_FAMILIA = {}
FUNCOES_PATCH = ('melodia', 'contramelodia', 'harmonia', 'baixo',
                 'ritmica', 'arpejo')


def _familia_efetiva(funcao, familia):
    if funcao in PATCH_POR_FUNCAO:
        return PATCH_POR_FUNCAO[funcao]
    return PATCH_POR_FAMILIA.get(familia, familia)


def aplicar_patches(especs_patch=(), especs_familia=(),
                    pasta=None):
    """Registra patches personalizados e devolve a lista p/ a
    auditoria. --patch aplica a melodia; --patch-familia
    familia=arquivo[:seletor] (ou funcao=...) troca uma familia/
    funcao; --patches pasta carrega arquivos nomeados pela
    familia/funcao (ex.: piano.syx, melodia.tfi, baixo.opm)."""
    pedidos = []
    for espec in especs_patch or ():
        pedidos.append(('funcao', 'melodia', espec))
    for espec in especs_familia or ():
        if '=' not in espec:
            raise ErroUso('--patch-familia espera '
                          'familia=arquivo[:seletor], ex.: '
                          'piano=banco.syx:E.PIANO 1 (recebido: %s)'
                          % espec)
        alvo, resto = espec.split('=', 1)
        alvo = alvo.strip().lower()
        if alvo in FUNCOES_PATCH:
            pedidos.append(('funcao', alvo, resto))
        elif alvo in PATCHES and alvo not in PATCHES_CUSTOM:
            pedidos.append(('familia', alvo, resto))
        else:
            raise ErroUso('alvo de patch desconhecido: %s '
                          '(funções: %s; famílias: %s)'
                          % (alvo, ', '.join(FUNCOES_PATCH),
                             ', '.join(sorted(
                                 k for k in PATCHES
                                 if k not in PATCHES_CUSTOM))))
    if pasta:
        if not os.path.isdir(pasta):
            raise ErroUso('--patches: pasta não encontrada: %s'
                          % pasta)
        for nome in sorted(os.listdir(pasta)):
            base, ext = os.path.splitext(nome)
            if ext.lower() not in EXTENSOES_PATCH:
                continue
            alvo = base.strip().lower()
            caminho = os.path.join(pasta, nome)
            if alvo in FUNCOES_PATCH:
                pedidos.append(('funcao', alvo, caminho))
            elif alvo in PATCHES and alvo not in PATCHES_CUSTOM:
                pedidos.append(('familia', alvo, caminho))
    auditoria_patches = []
    for tipo, alvo, espec in pedidos:
        caminho, seletor = parse_espec(espec)
        if not os.path.exists(caminho):
            raise ErroUso('arquivo de patch não encontrado: %s'
                          % caminho)
        try:
            p = escolher_patch(caminho, seletor)
        except PatchError as e:
            raise ErroUso(str(e))
        chave = 'custom:%s:%s' % (alvo, p['nome'])
        PATCHES[chave] = p['patch']
        PATCHES_CUSTOM[chave] = p
        if tipo == 'funcao':
            PATCH_POR_FUNCAO[alvo] = chave
        else:
            PATCH_POR_FAMILIA[alvo] = chave
        auditoria_patches.append(dict(
            alvo_tipo=tipo, alvo=alvo, nome=p['nome'],
            origem=p['origem'], nota=p['nota'],
            algoritmo_ym=p['patch'][0], feedback=p['patch'][1]))
    return auditoria_patches



# ---------------------------------------------------------------------
# 2c. .mod (ProTracker) + tradutor sample -> instrumento.
# Tracker nao tem instrumento GM, tem SAMPLES: o tradutor analisa
# cada sample (nome, duracao, loop, envelope, espectro) e decide,
# com registro na auditoria: percussivo/one-shot -> PCM DualPCM
# (sample de verdade a 13.750 Hz); melodic sustentado com loop ->
# patch FM 4-op aproximado por analise espectral (imita o carater,
# nao e clonagem); quadrada simples -> PSG. --mod-sample
# pcm|fm|auto forca o caminho. Fonte de desenvolvimento:
# mid2md_mod.py (embutido aqui p/ o arquivo unico/zipapp).
# ---------------------------------------------------------------------

SR_BASE_MOD = 8287.0      # taxa do sample na nota C-2 (period 428)
SR_PCM_MOD = 13750        # taxa de cada canal PCM do DualPCM
PPQ_MOD = 480             # 1 linha do tracker = semicolcheia = 120 ticks

# assinaturas conhecidas -> canais (M.K. 4ch e variantes 6/8ch)
ASSINATURAS_MOD = {
    b'M.K.': 4, b'M!K!': 4, b'FLT4': 4, b'4CHN': 4,
    b'6CHN': 6, b'8CHN': 8, b'FLT8': 8, b'CD81': 8, b'OKTA': 8,
    b'16CN': 16, b'32CN': 32,
}

# dicas de nome de sample (a cena nomeia sample; nome é evidência)
DICAS_BATERIA_MOD = [
    ('kick', ('kick', 'bassdrum', 'bass drum', 'bd_', 'bd ', 'bumbo')),
    ('snare', ('snare', 'caixa', 'sd_', 'clap', 'palma')),
    ('hat_fechado', ('hihat', 'hi-hat', 'hat', 'chimbal', 'hh_')),
    ('crash', ('crash', 'cymbal', 'prato')),
    ('tom', ('tom', 'conga', 'bongo')),
    ('ride', ('ride',)),
]
DICAS_FAMILIA_MOD = [
    ('baixo_synth', ('bass', 'baixo', 'sub')),
    ('pad', ('pad', 'string', 'corda', 'choir', 'coro', 'choir')),
    ('piano', ('piano', 'keys')),
    ('orgao_hammond', ('organ', 'orgao', 'órgão')),
    ('lead', ('lead', 'solo', 'synth', 'square', 'saw')),
    ('sino', ('bell', 'sino', 'glock')),
    ('harpa', ('harp', 'arpeggio', 'arp')),
]
# tipo de bateria -> nota GM (p/ reusar a alocação de bateria)
GM_POR_TIPO_MOD = {'kick': 36, 'snare': 38, 'hat_fechado': 42,
                   'hat_aberto': 46, 'crash': 49, 'tom': 47,
                   'ride': 51, 'perc': 56, 'perc_noise': 54}


def _periodo_para_midi(periodo, finetune=0):
    """Period ProTracker -> nota MIDI. C-2 (428) = MIDI 48, a
    convenção dos conversores tracker->MIDI; finetune em 1/8 de
    semitom desloca a afinação, não a nota escrita."""
    if periodo <= 0:
        return None
    return int(round(48 + 12 * math.log2(428.0 / periodo)))


def _fft_magnitudes_mod(amostras):
    n = 1
    while n < len(amostras):
        n *= 2
    a = [complex(amostras[i], 0.0) if i < len(amostras) else 0j
         for i in range(n)]
    j = 0
    for i in range(1, n):
        bit = n >> 1
        while j & bit:
            j ^= bit
            bit >>= 1
        j |= bit
        if i < j:
            a[i], a[j] = a[j], a[i]
    tam = 2
    while tam <= n:
        ang = -2 * math.pi / tam
        wlen = complex(math.cos(ang), math.sin(ang))
        for i in range(0, n, tam):
            w = 1 + 0j
            for k in range(tam // 2):
                u = a[i + k]
                v = a[i + k + tam // 2] * w
                a[i + k] = u + v
                a[i + k + tam // 2] = u - v
                w *= wlen
        tam *= 2
    return [abs(x) for x in a[:n // 2 + 1]]


def _estimar_f0(trecho, mags, bin_hz):
    """Fundamental real do sample tocado na taxa base (C-2).

    Sample .mod não declara nota base: cada um foi gravado/
    sintetizado numa afinação própria, e o período do tracker só
    diz a razão de reprodução. Quem manda no tom é a fundamental
    do sample. Estimativa por soma harmônica do espectro (o
    harmônico mais forte NÃO é a fundamental: piano/lead têm o
    2º harmônico acima dela) ponderada pela autocorrelação no
    período candidato (rejeita sub-harmônico sem energia).
    Devolve (f0_hz, confianca 0..1, autocorr)."""
    if not mags or bin_hz <= 0 or len(trecho) < 64:
        return 0.0, 0.0, 0.0

    def mag_em(freq):
        pos = freq / bin_hz
        i = int(pos)
        if i < 1 or i >= len(mags) - 1:
            return 0.0
        frac = pos - i
        return mags[i] * (1 - frac) + mags[i + 1] * frac

    # candidatos: picos do espectro e seus sub-harmônicos
    picos = []
    for i in range(2, len(mags) - 2):
        freq = i * bin_hz
        if 25 <= freq <= 2000 and mags[i] > mags[i - 1] \
                and mags[i] >= mags[i + 1]:
            picos.append((mags[i], freq))
    picos.sort(reverse=True)
    candidatos = set()
    for _mag, freq in picos[:24]:
        for div in (1, 2, 3):
            if freq / div >= 25:
                candidatos.add(round(freq / div, 2))
    if not candidatos:
        return 0.0, 0.0, 0.0
    media = sum(trecho) / len(trecho)
    xs = [x - media for x in trecho]
    energia = sum(x * x for x in xs) or 1e-12

    def autocorr(freq):
        lag = SR_BASE_MOD / freq
        if lag < 2 or lag >= len(xs) - 2:
            return 0.0
        i = int(lag)
        frac = lag - i
        soma = 0.0
        for j in range(len(xs) - i - 1):
            soma += xs[j] * (xs[j + i] * (1 - frac)
                             + xs[j + i + 1] * frac)
        return soma / energia * len(xs) / (len(xs) - lag)

    melhor = (0.0, 0.0, 0.0)   # score, freq, autocorr
    scores = []
    for freq in candidatos:
        harm = sum(mag_em(freq * k) / math.sqrt(k)
                   for k in range(1, 9) if freq * k < SR_BASE_MOD / 2)
        ac = autocorr(freq)
        score = harm * (0.3 + 0.7 * max(0.0, min(1.0, ac)))
        scores.append(score)
        if score > melhor[0]:
            melhor = (score, freq, ac)
    score, freq, ac = melhor
    if freq <= 0:
        return 0.0, 0.0, 0.0
    # refino parabólico no pico da fundamental, se ela tem energia
    i = int(round(freq / bin_hz))
    if 1 < i < len(mags) - 1 and mags[i] > 0.15 * (picos[0][0]
                                                   if picos else 0):
        a, b, c = mags[i - 1], mags[i], mags[i + 1]
        denom = a - 2 * b + c
        if denom:
            freq = (i + 0.5 * (a - c) / denom) * bin_hz
    # confiança: autocorrelação alta + score destacado do resto
    scores.sort(reverse=True)
    destaque = score / scores[1] if len(scores) > 1 and scores[1] \
        else 2.0
    confianca = max(0.0, min(1.0, 0.65 * max(0.0, ac)
                             + 0.35 * min(1.0, destaque / 2.0)))
    return freq, confianca, ac


def _analisar_sample(s):
    """Mede o sample: envelope, loop, espectro, ruído x tom.

    Devolve dict de evidências p/ o tradutor decidir e p/ a
    auditoria mostrar o porquê."""
    dados = s['dados']              # bytes assinados 8-bit
    n = len(dados)
    if n == 0:
        return dict(vazio=True)
    xs = [b / 128.0 for b in dados]
    dur = n / SR_BASE_MOD
    pico = max(abs(x) for x in xs) or 1e-9
    rms = math.sqrt(sum(x * x for x in xs) / n)
    # envelope em 16 janelas (RMS normalizado pelo pico de janela)
    janelas = []
    for i in range(16):
        ini = int(i * n / 16)
        fim = max(ini + 1, int((i + 1) * n / 16))
        seg = xs[ini:fim]
        janelas.append(math.sqrt(sum(x * x for x in seg) / len(seg)))
    jmax = max(janelas) or 1e-9
    env = [round(j / jmax, 3) for j in janelas]
    ataque_janela = env.index(max(env))
    sustain = sum(env[-4:]) / 4.0
    decaimento = sustain  # baixo = percussivo/pluck; alto = sustentado
    # cruzamentos por zero: ruído e onda aguda cruzam muito
    cruz = sum(1 for i in range(1, n) if (xs[i - 1] < 0) != (xs[i] < 0))
    taxa_cruz = cruz / max(1, n)
    # espectro: loop sustentado manda (é o som que fica); sem loop,
    # trecho mais forte (até 4096 amostras, Hann)
    if s['loop_len'] > 64:
        loop_xs = xs[s['loop_inicio']:
                     s['loop_inicio'] + s['loop_len']] or xs
        trecho = (loop_xs * (4096 // max(1, len(loop_xs)) + 1))[:4096]
    else:
        ini = int(ataque_janela * n / 16)
        trecho = xs[ini:ini + 4096]
    if len(trecho) < 1024 and s['loop_len'] > 2:
        loop_xs = xs[s['loop_inicio']:
                     s['loop_inicio'] + s['loop_len']] or xs
        trecho = (loop_xs * (4096 // max(1, len(loop_xs)) + 1))[:4096]
    if len(trecho) >= 64:
        janela = [x * (0.5 - 0.5 * math.cos(
            2 * math.pi * i / max(1, len(trecho) - 1)))
            for i, x in enumerate(trecho)]
        mags = _fft_magnitudes_mod(janela)
        total = sum(mags) or 1e-9
        centroide = sum(i * m for i, m in enumerate(mags)) / total
        centroide_hz = centroide * SR_BASE_MOD / (2 * (len(mags) - 1))
        # planicidade espectral: ruído ~1, tom puro ~0
        geo = math.exp(sum(math.log(m + 1e-12) for m in mags)
                       / len(mags))
        planicidade = geo / (total / len(mags))
        # fundamental real (soma harmônica + autocorrelação);
        # o pico mais forte costuma ser harmônico, não a f0
        bin_hz = SR_BASE_MOD / (2 * (len(mags) - 1))
        f0_hz, f0_conf, f0_ac = _estimar_f0(trecho, mags, bin_hz)
        pico_idx = max(1, int(round(f0_hz / bin_hz))) if f0_hz else 1
        # harmônicos relativos à fundamental (2x,3x,4x,5x)
        base_mag = mags[pico_idx] if pico_idx < len(mags) else 0.0
        harmonicos = []
        for mult in (2, 3, 4, 5):
            idx = pico_idx * mult
            harmonicos.append(round(
                mags[idx] / base_mag, 3)
                if idx < len(mags) and base_mag else 0.0)
        energia_f0 = base_mag / total
    else:
        centroide_hz, planicidade, f0_hz = 0.0, 1.0, 0.0
        f0_conf, f0_ac = 0.0, 0.0
        harmonicos, energia_f0 = [0, 0, 0, 0], 0.0
    nome = s['nome'].lower()
    tipo_bateria = None
    for tipo, palavras in DICAS_BATERIA_MOD:
        if any(p in nome for p in palavras):
            tipo_bateria = tipo
            break
    familia_dica = None
    for fam, palavras in DICAS_FAMILIA_MOD:
        if any(p in nome for p in palavras):
            familia_dica = fam
            break
    loop = s['loop_len'] > 2
    percussivo = (not loop and dur < 0.6 and decaimento < 0.35)
    ruidoso = planicidade > 0.25 or energia_f0 < 0.08
    # onda quadrada: harmônicos ímpares dominam os pares
    quadrada = (len(harmonicos) >= 3 and harmonicos[1] > 0.15
                and harmonicos[0] < harmonicos[1] * 0.6)
    return dict(
        vazio=False, duracao_seg=round(dur, 3), loop=loop,
        loop_inicio=s['loop_inicio'], loop_len=s['loop_len'],
        pico=round(pico, 3), rms=round(rms, 3), envelope=env,
        ataque_janela=ataque_janela, sustain_rel=round(sustain, 3),
        taxa_cruzamento_zero=round(taxa_cruz, 3),
        centroide_hz=round(centroide_hz), planicidade=round(
            planicidade, 3),
        f0_hz=round(f0_hz, 1), f0_confianca=round(f0_conf, 3),
        f0_autocorr=round(f0_ac, 3), harmonicos=harmonicos,
        energia_fundamental=round(energia_f0, 3),
        tipo_bateria_nome=tipo_bateria, familia_dica=familia_dica,
        percussivo=percussivo, ruidoso=ruidoso, quadrada=quadrada)


def _patch_fm_do_sample(an, familia_dica=None):
    """Patch FM 4-op aproximado a partir da análise espectral.

    Algoritmo 4 (dois pares modulador->carrier) p/ caráter geral;
    7 (aditivo) p/ onda quase senoidal/quadrada com harmônicos
    medidos; 5 (três carriers) p/ pad/cordas sustentado. Envelope
    do sample vira AR/DR/SL/RR; loop = sustain alto. Imita o
    caráter — sample com formante/ruído não vira clone."""
    harm = an.get('harmonicos') or [0, 0, 0, 0]
    brilho = min(1.0, (an.get('centroide_hz', 800) or 800) / 3500.0)
    sust = an.get('sustain_rel', 0.5)
    ataque = an.get('ataque_janela', 0)
    ar = 31 if ataque == 0 else max(18, 31 - ataque * 4)
    if an.get('loop'):
        dr, sl, d2r = 6, 0, 0
    elif sust < 0.15:
        dr, sl, d2r = 17, 7, 10      # pluck/percussivo melódico
    elif sust < 0.4:
        dr, sl, d2r = 12, 4, 6
    else:
        dr, sl, d2r = 8, 1, 2
    rr = 7
    # TL do modulador: harmônico forte/brilho alto = TL menor
    tl_mod = int(round(30 - 20 * max(brilho, min(1.0, harm[0] * 1.6))))
    tl_mod = max(8, min(38, tl_mod))
    mult_mod = 2 if harm[0] >= harm[1] else 3
    if an.get('quadrada') or familia_dica == 'lead' and brilho < 0.35:
        # aditivo: carriers nos harmônicos medidos 1/2/3/5
        def tl_h(rel):
            return max(6, min(60, int(round(
                10 - 18 * math.log10(max(rel, 0.01))))))
        ops = [(1, 1, 8, ar, dr, d2r, sl, rr),
               (1, 2, tl_h(harm[0]), ar, dr, d2r, sl, rr),
               (1, 3, tl_h(harm[1]), ar, dr, d2r, sl, rr),
               (1, 5, tl_h(harm[3]), ar, dr, d2r, sl, rr)]
        return (7, 0, ops)
    if familia_dica in ('pad', 'cordas_ensemble') or sust > 0.75:
        ops = [(1, 1, tl_mod + 6, min(ar, 20), 6, 0, 0, rr),
               (1, 1, 20, min(ar, 20), 6, 0, 0, rr),
               (5, 2, 28, min(ar, 18), 6, 0, 0, rr),
               (5, 1, 24, min(ar, 18), 6, 0, 0, rr)]
        return (5, 1, ops)
    fb = 4 if brilho > 0.6 else 2
    ops = [(1, 1, tl_mod, ar, dr, d2r, sl, rr),
           (1, 1, 6, ar, dr, d2r, sl, rr),
           (1, mult_mod, min(45, tl_mod + 10), ar,
            min(20, dr + 2), d2r, sl, rr),
           (1, 1, 11, ar, dr, d2r, sl, rr)]
    return (4, fb, ops)


def _reamostrar_pcm(s, max_seg=1.2):
    """Sample .mod (8-bit assinado @8287 na nota base) -> unsigned
    8-bit @13.750 Hz p/ o PCM do DualPCM, com fade de saída e
    teto de duração (sample longo truncado é declarado)."""
    dados = s['dados']
    n = len(dados)
    max_n = int(SR_BASE_MOD * max_seg)
    truncado = n > max_n
    if truncado:
        dados = dados[:max_n]
        n = max_n
    # loop curto de percussão não faz sentido no PCM: toca uma vez
    saida_n = max(1, int(n * SR_PCM_MOD / SR_BASE_MOD))
    out = bytearray()
    pico = max((abs(b) for b in dados), default=1) or 1
    ganho = 120.0 / pico
    for i in range(saida_n):
        pos = i * SR_BASE_MOD / SR_PCM_MOD
        i0 = int(pos)
        i1 = min(n - 1, i0 + 1)
        frac = pos - i0
        v = dados[i0] * (1 - frac) + dados[i1] * frac
        # fade nos últimos 5% p/ não clicar
        if i > saida_n * 0.95:
            v *= (saida_n - i) / max(1, saida_n * 0.05)
        out.append(max(0, min(255, round(128 + v * ganho))))
    return bytes(out), truncado


def _decidir_sample(s, an, modo='auto'):
    """Tradutor: devolve (decisao, motivo). decisao em
    'pcm' (sample de verdade), 'fm' (patch aproximado), 'psg'
    (quadrada), 'bateria_pcm' (percussão no PCM/noise)."""
    if an.get('vazio'):
        return 'fm', 'sample vazio: patch FM genérico, sem notas'
    if modo == 'pcm':
        if an['tipo_bateria_nome'] or (an['percussivo']
                                       and an['ruidoso']):
            return 'bateria_pcm', '--mod-sample pcm forçado'
        return 'pcm', '--mod-sample pcm forçado (sample melódico '\
                      'toca no PCM, orçamento de 2 canais)'
    if modo == 'fm':
        if an['tipo_bateria_nome'] or (an['percussivo']
                                       and an['ruidoso']):
            return 'bateria_pcm', ('--mod-sample fm, mas percussão '\
                                   'continua na bateria PCM/noise')
        return 'fm', '--mod-sample fm forçado'
    # auto
    if an['tipo_bateria_nome']:
        return 'bateria_pcm', ('nome indica bateria (%s)'
                               % an['tipo_bateria_nome'])
    if an['percussivo'] and an['ruidoso']:
        return 'bateria_pcm', ('curto (%.2fs), decaimento rápido e '\
                               'ruidoso: percussão' % an['duracao_seg'])
    if an['percussivo'] and an['duracao_seg'] < 0.18:
        return 'bateria_pcm', ('one-shot curtíssimo (%.2fs) sem '\
                               'loop: percussão' % an['duracao_seg'])
    if an['quadrada'] and an['loop'] and \
            (an['familia_dica'] in ('baixo_synth', 'lead')
             or an['centroide_hz'] < 1600):
        return 'psg', ('onda quadrada em loop (harmônicos ímpares): '\
                       'PSG quadrado é a tradução natural')
    if an['loop']:
        return 'fm', ('melódico sustentado com loop: patch FM '\
                      'aproximado por análise espectral')
    if an['duracao_seg'] < 0.4 and not an['ruidoso']:
        return 'pcm', ('one-shot melódico curto (%.2fs): sample de '\
                       'verdade no PCM preserva o ataque'
                       % an['duracao_seg'])
    return 'fm', ('sample longo sem loop (%.2fs): FM aproximado '\
                  '(PCM inteiro estouraria orçamento/memória)'
                  % an['duracao_seg'])


def parse_mod(path, modo_sample='auto'):
    """Lê .mod ProTracker e devolve (midi_dict, info_mod).

    midi_dict tem o mesmo formato de parse_midi (notes com
    channel/pitch/velocity/start_tick/end_tick/program/...), p/
    reusar classificação de função, alocador e julgamento. Cada
    (canal tracker, sample) vira um canal sintético; bateria vai
    p/ o canal 9 com nota GM do tipo. info_mod traz samples,
    decisões do tradutor, efeitos cobertos/ignorados e patches FM
    gerados (chave 'mod:<n>') p/ registrar em PATCHES."""
    data = open(path, 'rb').read()
    if len(data) < 1084:
        raise ValueError('arquivo .mod curto demais (%d bytes)'
                         % len(data))
    titulo = data[:20].split(b'\0')[0].decode('latin-1').strip()
    assinatura = data[1080:1084]
    if assinatura in ASSINATURAS_MOD:
        n_canais = ASSINATURAS_MOD[assinatura]
        n_samples = 31
    elif assinatura[:2].isdigit() and assinatura[2:] == b'CH':
        n_canais = int(assinatura[:2])
        n_samples = 31
    else:
        # .mod antigo de 15 samples (sem assinatura): 4 canais
        n_canais, n_samples = 4, 15
        assinatura = b'(15 samples)'
    samples = []
    pos = 20
    for i in range(n_samples):
        nome = data[pos:pos + 22].split(b'\0')[0].decode(
            'latin-1').strip()
        comprimento = struct.unpack('>H', data[pos + 22:pos + 24])[0] * 2
        finetune = data[pos + 24] & 0x0F
        if finetune >= 8:
            finetune -= 16
        volume = min(64, data[pos + 25])
        loop_inicio = struct.unpack('>H', data[pos + 26:pos + 28])[0] * 2
        loop_len = struct.unpack('>H', data[pos + 28:pos + 30])[0] * 2
        samples.append(dict(indice=i + 1, nome=nome,
                            comprimento=comprimento,
                            finetune=finetune, volume=volume,
                            loop_inicio=loop_inicio,
                            loop_len=loop_len, dados=b''))
        pos += 30
    if n_samples == 31:
        song_len = data[950]
        restart = data[951]
        ordens = list(data[952:952 + 128])
        pos = 1084
    else:
        song_len = data[470]
        restart = data[471]
        ordens = list(data[472:472 + 128])
        pos = 600
    ordens = ordens[:song_len]
    n_patterns = (max(ordens) + 1) if ordens else 0
    # FLT8 guarda patterns de 4 canais em pares; tratamos como 8ch
    # padrão (patterns de 64 linhas x canais), limitação declarada.
    tam_pattern = 64 * n_canais * 4
    patterns = []
    for p in range(n_patterns):
        ini = pos + p * tam_pattern
        patterns.append(data[ini:ini + tam_pattern])
    pos += n_patterns * tam_pattern
    for s in samples:
        n = s['comprimento']
        bruto = data[pos:pos + n]
        pos += n
        # 8-bit assinado; primeiros 2 bytes costumam ser zerados
        s['dados'] = [b - 256 if b >= 128 else b for b in bruto]
        if len(s['dados']) < n:
            s['dados'] += [0] * (n - len(s['dados']))

    # --- tradutor sample -> instrumento (decisão por sample)
    decisoes = []
    patches_mod = {}
    samples_pcm = []      # lista p/ montar_linhas (ajustes)
    for s in samples:
        if s['comprimento'] == 0:
            continue
        an = _analisar_sample(s)
        decisao, motivo = _decidir_sample(s, an, modo_sample)
        s['analise'] = an
        s['decisao'] = decisao
        afinacao = _calibrar_afinacao(s, an, decisao)
        s['afinacao'] = afinacao
        entrada = dict(sample=s['indice'], nome=s['nome'],
                       decisao=decisao, motivo=motivo,
                       afinacao=afinacao,
                       analise={k: an[k] for k in (
                           'duracao_seg', 'loop', 'sustain_rel',
                           'centroide_hz', 'planicidade', 'f0_hz',
                           'f0_confianca', 'f0_autocorr',
                           'harmonicos', 'percussivo', 'ruidoso',
                           'quadrada', 'tipo_bateria_nome',
                           'familia_dica') if k in an})
        if decisao in ('pcm', 'bateria_pcm'):
            u8, truncado = _reamostrar_pcm(s)
            s['pcm_idx'] = len(samples_pcm)
            samples_pcm.append(dict(
                nome='MOD %d %s' % (s['indice'], s['nome'] or 'sample'),
                u8=u8, truncado=truncado,
                # PCM melódico: nota base = tom real do sample na
                # taxa base; a nota corrigida reproduz na mesma
                # razão do tracker, sem corrigir duas vezes
                nota_base=48 + afinacao['shift_semitons']))
            entrada['pcm_bytes'] = len(u8)
            entrada['pcm_truncado'] = truncado
        if decisao in ('fm', 'psg'):
            chave = 'mod:%d' % s['indice']
            patches_mod[chave] = dict(
                patch=_patch_fm_do_sample(an, an.get('familia_dica')),
                nome='MOD %s' % (s['nome'] or 'sample %d'
                                 % s['indice']),
                origem='sample .mod %d (%s)' % (s['indice'],
                                                s['nome']),
                nota=motivo)
            s['familia_mod'] = chave
            entrada['patch_fm'] = chave
        decisoes.append(entrada)

    # --- patterns -> notas (efeitos que afetam nota/volume/tempo)
    notas = []
    efeitos_vistos = Counter()
    efeitos_ignorados = Counter()
    speed, tempo = 6, 125
    bpm_eventos = [(0, 6 * tempo / speed)]
    # canal sintético por (canal tracker, sample); bateria = 9
    canal_sintetico = {}
    nomes_canal = {}
    proximo_canal = 0

    def canal_de(canal_tracker, sample_idx, eh_bateria):
        nonlocal proximo_canal
        if eh_bateria:
            return 9
        chave = (canal_tracker, sample_idx)
        if chave not in canal_sintetico:
            if proximo_canal == 9:
                proximo_canal += 1
            if proximo_canal > 15:
                # sem canal sintético livre: junta no canal tracker
                canal_sintetico[chave] = canal_tracker % 16
                if canal_sintetico[chave] == 9:
                    canal_sintetico[chave] = 8
            else:
                canal_sintetico[chave] = proximo_canal
                proximo_canal += 1
            s = samples[sample_idx - 1] if sample_idx else None
            nomes_canal[canal_sintetico[chave]] = (
                (s['nome'] if s else '') or
                'tracker ch%d' % (canal_tracker + 1))
        return canal_sintetico[chave]

    # estado por canal tracker
    estado = [dict(sample=0, periodo=0, volume=64, nota_aberta=None,
                   porta_alvo=0) for _ in range(n_canais)]
    linha_global = 0
    ordem_idx = 0
    visitadas = Counter()
    max_linhas = 64 * 256
    while ordem_idx < len(ordens) and linha_global < max_linhas:
        pat_idx = ordens[ordem_idx]
        visitadas[ordem_idx] += 1
        if visitadas[ordem_idx] > 2:
            break  # loop de ordem (Bxx p/ trás): toca 2x e para
        pat = patterns[pat_idx] if pat_idx < len(patterns) else b''
        salto = None
        quebra = None
        for linha in range(64):
            for ch in range(n_canais):
                off = (linha * n_canais + ch) * 4
                if off + 4 > len(pat):
                    continue
                b0, b1, b2, b3 = pat[off:off + 4]
                periodo = ((b0 & 0x0F) << 8) | b1
                sample_idx = (b0 & 0xF0) | (b2 >> 4)
                efeito, param = b2 & 0x0F, b3
                st = estado[ch]
                if sample_idx:
                    st['sample'] = sample_idx
                    s_tmp = samples[sample_idx - 1] \
                        if sample_idx <= len(samples) else None
                    if s_tmp:
                        st['volume'] = s_tmp['volume']
                if efeito or param:
                    efeitos_vistos[efeito] += 1
                # efeitos de andamento/estrutura primeiro
                if efeito == 0x0F and param:
                    if param < 32:
                        speed = param
                    else:
                        tempo = param
                    bpm_eventos.append(
                        (linha_global * (PPQ_MOD // 4),
                         6 * tempo / max(1, speed)))
                elif efeito == 0x0B:
                    salto = param
                elif efeito == 0x0D:
                    quebra = (param >> 4) * 10 + (param & 0x0F)
                # volume
                if efeito == 0x0C:
                    st['volume'] = min(64, param)
                elif efeito == 0x0A:
                    st['volume'] = max(0, min(64, st['volume']
                                              + (param >> 4)
                                              - (param & 0x0F)))
                elif efeito == 0x0E and (param >> 4) in (0xA, 0xB):
                    delta = param & 0x0F
                    st['volume'] = max(0, min(64, st['volume'] + (
                        delta if (param >> 4) == 0xA else -delta)))
                # nota
                s = samples[st['sample'] - 1] \
                    if 1 <= st['sample'] <= len(samples) else None
                if periodo and s and s['comprimento']:
                    pitch = _periodo_para_midi(periodo,
                                               s['finetune'])
                    eh_bateria = s.get('decisao') == 'bateria_pcm'
                    porta = efeito in (0x03, 0x05)
                    if porta and st['nota_aberta'] is not None:
                        # tone portamento: desliza sem retrigger;
                        # aproxima mudando o pitch da nota aberta
                        st['nota_aberta']['pitch'] = pitch + \
                            s.get('afinacao', {}).get(
                                'shift_semitons', 0)
                        efeitos_vistos['portamento_aproximado'] += 1
                    else:
                        # fecha nota anterior do canal
                        if st['nota_aberta'] is not None:
                            st['nota_aberta']['end_tick'] = \
                                linha_global * (PPQ_MOD // 4)
                            st['nota_aberta'] = None
                        atraso = 0
                        if efeito == 0x0E and (param >> 4) == 0xD:
                            atraso = 1 if (param & 0x0F) >= speed // 2 \
                                else 0
                        ini_linha = linha_global + atraso
                        canal = canal_de(ch, st['sample'], eh_bateria)
                        vel = max(1, min(127, round(
                            st['volume'] / 64 * 127)))
                        nota = dict(
                            channel=canal,
                            pitch=(GM_POR_TIPO_MOD.get(
                                s['analise'].get(
                                    'tipo_bateria_nome')
                                or ('hat_fechado'
                                    if s['analise'].get('ruidoso')
                                    else 'kick'), 36)
                                if eh_bateria else
                                pitch + s.get('afinacao', {}).get(
                                    'shift_semitons', 0)),
                            velocity=vel,
                            start_tick=ini_linha * (PPQ_MOD // 4),
                            end_tick=(ini_linha + 1) * (PPQ_MOD // 4),
                            track=canal,
                            program=_programa_do_sample(s),
                            bank_msb=0, bank_lsb=0, cc7=127,
                            cc11=127, pan=64,
                            mod_sample=s['indice'],
                            mod_canal_tracker=ch)
                        if s.get('decisao') == 'pcm':
                            nota['mod_pcm'] = True
                            nota['mod_pcm_idx'] = s['pcm_idx']
                        if s.get('decisao') == 'bateria_pcm':
                            nota['mod_pcm_idx'] = s['pcm_idx']
                            # razão de reprodução do período
                            # escrito (C-3 = +12 = dobro da taxa);
                            # sem isso drum tocado fora do C-2
                            # sai em outra oitava/velocidade
                            nota['mod_rel_periodo'] = pitch - 48
                        if s.get('familia_mod'):
                            nota['familia_mod'] = s['familia_mod']
                        if s.get('decisao') == 'psg':
                            nota['forcar_psg'] = True
                        if efeito == 0x09 and param:
                            nota['mod_offset'] = param * 256
                        notas.append(nota)
                        st['nota_aberta'] = nota
                        st['periodo'] = periodo
                        # retrigger E9x: repete dentro da linha;
                        # aproxima com hit extra na linha seguinte
                        if efeito == 0x0E and (param >> 4) == 0x9 \
                                and (param & 0x0F):
                            efeitos_vistos['retrigger_aproximado'] += 1
                elif periodo == 0 and efeito == 0x0E \
                        and (param >> 4) == 0xC:
                    # note cut
                    if st['nota_aberta'] is not None:
                        st['nota_aberta']['end_tick'] = \
                            linha_global * (PPQ_MOD // 4)
                        st['nota_aberta'] = None
                # slides de pitch sem nota nova: registra aproximação
                if efeito in (0x01, 0x02) and param \
                        and st['nota_aberta'] is not None:
                    efeitos_vistos['pitch_slide_aproximado'] += 1
                if efeito in (0x00, 0x04, 0x06, 0x07, 0x08) and param:
                    # arpejo/vibrato/tremolo/pan: não traduzem p/
                    # a grade de semicolcheia; contados, não fingidos
                    efeitos_ignorados[efeito] += 1
            linha_global += 1
            if quebra is not None:
                # Dxx: pula p/ a linha indicada da próxima ordem
                # (aproximação: ordens seguintes começam na linha 0
                # da grade; o deslocamento é registrado)
                efeitos_vistos['pattern_break'] += 1
                break
        if salto is not None:
            ordem_idx = salto
        else:
            ordem_idx += 1
    for st in estado:
        if st['nota_aberta'] is not None:
            st['nota_aberta']['end_tick'] = \
                linha_global * (PPQ_MOD // 4)
    # duração padrão: nota melódica sustenta até a próxima do canal
    # (já fechada acima); one-shot PCM/bateria dura 1 linha
    for n in notas:
        if n['end_tick'] <= n['start_tick']:
            n['end_tick'] = n['start_tick'] + PPQ_MOD // 4
    notas.sort(key=lambda n: (n['start_tick'], n['channel'],
                              n['pitch']))
    max_tick = linha_global * (PPQ_MOD // 4)
    bpm = bpm_eventos[0][1] if bpm_eventos else 125.0
    # BPM dominante ponderado por linhas
    peso = Counter()
    for i, (tick, b) in enumerate(bpm_eventos):
        prox = bpm_eventos[i + 1][0] if i + 1 < len(bpm_eventos) \
            else max_tick
        peso[round(b, 2)] += max(0, prox - tick)
    if peso:
        bpm = peso.most_common(1)[0][0]
    duracao = max_tick / PPQ_MOD * 60.0 / bpm if bpm else 0.0
    track_names = {ch: nome for ch, nome in nomes_canal.items()}
    track_names[9] = 'bateria (samples .mod)'
    midi = dict(
        format=1, ppq=PPQ_MOD, notes=notas, max_tick=max_tick,
        tempo_events=[(t, int(60e6 / b)) for t, b in bpm_eventos],
        dominant_us=int(60e6 / bpm), bpm=bpm,
        duration_sec=duracao, time_sig=(4, 4),
        time_sigs=[(0, 4, 4)], track_names=track_names,
        track_channels={ch: {ch} for ch in track_names},
        pitch_bend_count={}, pitch_bend_range={}, pan_values={},
        mod_count={}, sysex_count=0, sustain_held=0)
    info = dict(
        formato='ProTracker .mod', titulo=titulo,
        assinatura=assinatura.decode('latin-1'),
        canais_tracker=n_canais, samples_total=len(samples),
        patterns=n_patterns, ordens=len(ordens),
        linhas=linha_global, modo_sample=modo_sample,
        decisoes=decisoes, patches_mod=patches_mod,
        samples_pcm=samples_pcm,
        efeitos_vistos={str(k): v for k, v in
                        sorted(efeitos_vistos.items(),
                               key=lambda kv: str(kv[0]))},
        efeitos_ignorados={hex(k): v for k, v in
                           sorted(efeitos_ignorados.items())},
        limites=[
            'efeitos de tracker nem todos traduzem: arpejo (0xx), '
            'vibrato (4xx/6xx), tremolo (7xx) e pan (8xx) são '
            'contados e ignorados na grade de semicolcheia; '
            'portamento/slide são aproximados no pitch',
            'sample melódico sustentado vira patch FM aproximado '
            'por análise espectral, não clonagem do sample',
            'sample PCM longo é truncado em 1,2 s (declarado por '
            'sample); orçamento DualPCM = 2 canais, bateria tem '
            'prioridade sobre sample melódico no PCM',
            'direitos dos samples são de quem fez o .mod; o '
            'arranjo carrega os samples PCM decididos',
        ])
    return midi, info


def _calibrar_afinacao(s, an, decisao):
    """Afinação real do sample -> shift em semitons.

    O período do tracker só define a razão de reprodução: quem
    manda no tom é a fundamental do sample tocado na taxa base
    (C-2 = period 428, nota escrita MIDI 48). Sample gravado em
    outra afinação soa deslocado do escrito — e cada sample tem
    a sua, então sem calibrar cada instrumento sai num tom.
    Shift inteiro aplicado às notas FM/PSG (e à nota base do
    PCM melódico); resíduo em cents registrado. Percussão não
    calibra tom (playback preserva a razão do período escrito);
    sample ruidoso/sem fundamental confiável fica como escrito."""
    f0 = an.get('f0_hz') or 0.0
    conf = an.get('f0_confianca') or 0.0
    base = dict(f0_hz=f0, confianca=conf,
                finetune=s['finetune'], shift_semitons=0,
                offset_semitons=None, residuo_cents=None,
                aplicado=False)
    if decisao == 'bateria_pcm':
        base['motivo'] = ('percussão: tom não calibra; playback '
                          'PCM preserva a razão do período escrito')
        return base
    if not f0 or conf < 0.45 or an.get('planicidade', 1) > 0.45:
        base['motivo'] = ('fundamental sem confiança (conf %.2f, '
                          'planicidade %.2f): mantém nota escrita'
                          % (conf, an.get('planicidade', 1)))
        return base
    offset = (69 + 12 * math.log2(f0 / 440.0) - 48
              + s['finetune'] / 8.0)
    shift = int(round(offset))
    base.update(offset_semitons=round(offset, 2),
                shift_semitons=shift,
                residuo_cents=round((offset - shift) * 100),
                aplicado=shift != 0,
                motivo=('fundamental %.1f Hz na taxa base: soa '
                        '%+.2f semitons da nota escrita'
                        % (f0, offset)))
    return base


def _programa_do_sample(s):
    """Programa GM representativo p/ classificação de função."""
    an = s.get('analise') or {}
    fam = an.get('familia_dica')
    return {'baixo_synth': 38, 'pad': 88, 'piano': 0,
            'orgao_hammond': 16, 'lead': 80, 'sino': 9,
            'harpa': 46}.get(fam, 80)


# Nomes GM (0-127) p/ auditoria de tradução instrumento a instrumento
NOMES_GM = [
    'Piano acústico', 'Piano brilhante', 'Piano elétrico (grand)',
    'Piano honky-tonk', 'Piano elétrico 1', 'Piano elétrico 2',
    'Cravo', 'Clavinet', 'Celesta', 'Glockenspiel', 'Caixa de música',
    'Vibrafone', 'Marimba', 'Xilofone', 'Sinos tubulares', 'Dulcimer',
    'Órgão Hammond', 'Órgão percussivo', 'Órgão rock', 'Órgão de igreja',
    'Órgão de palheta', 'Acordeão', 'Harmônica', 'Bandoneão',
    'Violão nylon', 'Violão aço', 'Guitarra jazz', 'Guitarra limpa',
    'Guitarra muted', 'Guitarra overdrive', 'Guitarra distorção',
    'Harmônicos de guitarra', 'Baixo acústico', 'Baixo elétrico (dedo)',
    'Baixo elétrico (palheta)', 'Baixo fretless', 'Baixo slap 1',
    'Baixo slap 2', 'Baixo synth 1', 'Baixo synth 2', 'Violino',
    'Viola', 'Violoncelo', 'Contrabaixo', 'Cordas tremolo',
    'Cordas pizzicato', 'Harpa', 'Tímpanos', 'Cordas ensemble 1',
    'Cordas ensemble 2', 'Cordas synth 1', 'Cordas synth 2',
    'Coro aahs', 'Coro oohs', 'Voz synth', 'Orquestra hit',
    'Trompete', 'Trombone', 'Tuba', 'Trompete com surdina', 'Trompa',
    'Seção de metais', 'Metais synth 1', 'Metais synth 2',
    'Sax soprano', 'Sax alto', 'Sax tenor', 'Sax barítono', 'Oboé',
    'Corne inglês', 'Fagote', 'Clarinete', 'Flauta piccolo', 'Flauta',
    'Flauta doce', 'Flauta de pã', 'Garrafa soprada', 'Shakuhachi',
    'Assobio', 'Ocarina', 'Lead square', 'Lead sawtooth',
    'Lead calliope', 'Lead chiff', 'Lead charang', 'Lead voz',
    'Lead fifths', 'Lead baixo+lead', 'Pad new age', 'Pad quente',
    'Pad polissynth', 'Pad coro', 'Pad arco', 'Pad metálico',
    'Pad halo', 'Pad sweep', 'FX chuva', 'FX trilha sonora',
    'FX cristal', 'FX atmosfera', 'FX brilho', 'FX duendes',
    'FX ecos', 'FX ficção', 'Sitar', 'Banjo', 'Shamisen', 'Koto',
    'Kalimba', 'Gaita de fole', 'Violino folk', 'Shanai',
    'Sino de trenó', 'Agogô', 'Tambores de aço', 'Bloco de madeira',
    'Tambor taiko', 'Tom melódico', 'Tambor synth', 'Prato reverso',
    'Traste de guitarra', 'Ruído de respiração', 'Costa do mar',
    'Canto de pássaro', 'Telefone', 'Helicóptero', 'Aplauso',
    'Tiro']


def familia_do_programa(program):
    """Programa GM/XG -> família/patch. Tabela completa das 16
    famílias GM com subfamílias quando a diferença é audível;
    nenhum programa cai em patch genérico errado."""
    p = program
    if p in (0, 1, 3):
        return 'piano'
    if p in (2, 4, 5):
        return 'epiano'
    if p == 6:
        return 'cravo'
    if p == 7:
        return 'clav'
    if p in (8, 10, 11):
        return 'celesta'
    if p in (9, 14):
        return 'sino'
    if p in (12, 13):
        return 'marimba'
    if p == 15:
        return 'harpa'
    if p in (16, 17, 18):
        return 'orgao_hammond'
    if p in (19, 20):
        return 'orgao_igreja'
    if p in (21, 22, 23):
        return 'acordeao'
    if p in (24, 25):
        return 'violao'
    if p in (26, 27):
        return 'guitarra_limpa'
    if p == 28:
        return 'muted'
    if p in (29, 30, 31):
        return 'dist'
    if p == 32:
        return 'baixo_acustico'
    if 33 <= p <= 37:
        return 'baixo_eletrico'
    if p in (38, 39):
        return 'baixo_synth'
    if 40 <= p <= 44:
        return 'cordas_solo'
    if p == 45:
        return 'pizzicato'
    if p == 46:
        return 'harpa'
    if p == 47:
        return 'percussivo'  # tímpanos melódicos
    if 48 <= p <= 51:
        return 'cordas_ensemble'
    if p in (52, 53, 54):
        return 'coro'
    if p == 55:
        return 'brass'  # orquestra hit
    if p in (56, 59):
        return 'trompete'
    if p in (57, 58, 60):
        return 'trombone'
    if p in (61, 62, 63):
        return 'brass'
    if 64 <= p <= 67:
        return 'sax'
    if p in (68, 69, 70):
        return 'reed'
    if p == 71:
        return 'clarinete'
    if 72 <= p <= 79:
        return 'flauta'
    if 80 <= p <= 87:
        return 'lead'
    if 88 <= p <= 95:
        return 'pad'
    if 96 <= p <= 103:
        return 'fx_synth'
    if 104 <= p <= 111:
        return 'etnico'
    if 112 <= p <= 119:
        return 'percussivo'
    return 'fx_synth'  # 120-127 SFX: aproximação documentada



# ---------------------------------------------------------------------
# 3. Análise: função de cada canal MIDI
# ---------------------------------------------------------------------

DICAS_NOME = [
    ('melodia', ('lead', 'melod', 'motivo', 'vocal', 'solo', 'tema')),
    ('baixo', ('bass', 'baixo', 'sub')),
    ('harmonia', ('pad', 'corda', 'string', 'chorus', 'choir', 'coro',
                  'harmon')),
    ('arpejo', ('arp',)),
    ('ritmica', ('muted', 'ritm', 'rhythm', 'comp')),
    ('bateria', ('drum', 'bateria', 'perc', 'kit')),
]
FAMILIA_LEADNESS = {'lead': 1.0, 'reed': 0.9, 'sax': 0.9,
                    'clarinete': 0.85, 'flauta': 0.9,
                    'brass': 0.8, 'trompete': 0.85, 'trombone': 0.7,
                    'dist': 0.8, 'guitarra_limpa': 0.7, 'violao': 0.6,
                    'piano': 0.6, 'epiano': 0.6, 'cravo': 0.6,
                    'clav': 0.6, 'orgao': 0.6, 'orgao_hammond': 0.65,
                    'orgao_igreja': 0.55, 'acordeao': 0.65,
                    'sino': 0.5, 'celesta': 0.55, 'marimba': 0.55,
                    'harpa': 0.5, 'cordas': 0.4, 'cordas_solo': 0.75,
                    'cordas_ensemble': 0.4, 'pizzicato': 0.45,
                    'coro': 0.4, 'pad': 0.2, 'fx_synth': 0.3,
                    'etnico': 0.6, 'percussivo': 0.4, 'muted': 0.3,
                    'baixo': 0.0, 'baixo_acustico': 0.0,
                    'baixo_eletrico': 0.0, 'baixo_synth': 0.0,
                    'lead_soft': 0.7}
FAMILIAS_BAIXO = ('baixo', 'baixo_acustico', 'baixo_eletrico',
                  'baixo_synth')


def _clamp01(x):
    return max(0.0, min(1.0, x))


def analisar_canais(midi):
    ppq = midi['ppq']
    por_canal = defaultdict(list)
    for n in midi['notes']:
        por_canal[n['channel']].append(n)
    nomes_canal = {}
    for trk, chans in midi['track_channels'].items():
        nome = midi['track_names'].get(trk, '')
        for ch in chans:
            if nome and ch not in nomes_canal:
                nomes_canal[ch] = nome
    total_beats = max(1.0, midi['max_tick'] / ppq)
    infos = {}
    for ch, ns in sorted(por_canal.items()):
        programas = Counter(n['program'] for n in ns)
        prog_dom = programas.most_common(1)[0][0]
        familia = familia_do_programa(prog_dom)
        pitches = [n['pitch'] for n in ns]
        # polifonia média: notas ativas amostradas nos onsets
        eventos = []
        for n in ns:
            eventos.append((n['start_tick'], 1))
            eventos.append((n['end_tick'], -1))
        eventos.sort(key=lambda e: (e[0], -e[1]))
        ativa = pico = soma = cont = 0
        for _, d in eventos:
            ativa += d
            pico = max(pico, ativa)
            if d > 0:
                soma += ativa
                cont += 1
        nome = nomes_canal.get(ch, '')
        dicas = set()
        for funcao, palavras in DICAS_NOME:
            if any(p in nome.lower() for p in palavras):
                dicas.add(funcao)
        eh_bateria = (ch == 9 or 'bateria' in dicas
                      or any(n['bank_msb'] >= 126 for n in ns))
        media_pitch = sum(pitches) / len(pitches)
        media_vel = sum(n['velocity'] for n in ns) / len(ns)
        media_dur = sum((n['end_tick'] - n['start_tick']) / ppq
                        for n in ns) / len(ns)
        densidade = len(ns) / total_beats
        poli_media = soma / cont if cont else 1.0
        mono = 1.0 / max(1.0, poli_media)
        notabilidade = (
            0.30 * _clamp01((media_pitch - 52) / 28)
            + 0.18 * (media_vel / 127)
            + 0.20 * mono
            + 0.17 * FAMILIA_LEADNESS.get(familia, 0.5)
            + 0.15 * _clamp01(densidade / 2.0)
            + (0.35 if 'melodia' in dicas else 0.0)
            - (0.25 if densidade > 6 else 0.0)
            - (0.20 if poli_media > 2.2 else 0.0))
        score_baixo = (
            (0.55 if familia in FAMILIAS_BAIXO else 0.0)
            + 0.35 * _clamp01((56 - media_pitch) / 22)
            + 0.10 * mono
            + (0.35 if 'baixo' in dicas else 0.0))
        infos[ch] = dict(
            canal=ch, nome=nome, notas=len(ns),
            programas=sorted(programas), programa_dominante=prog_dom,
            familia=familia, pitch_medio=round(media_pitch, 1),
            pitch_min=min(pitches), pitch_max=max(pitches),
            velocity_media=round(media_vel, 1),
            duracao_media_beats=round(media_dur, 2),
            densidade_notas_por_beat=round(densidade, 2),
            polifonia_media=round(poli_media, 2),
            polifonia_pico=pico,
            notabilidade=round(notabilidade, 3),
            score_baixo=round(score_baixo, 3),
            bateria=eh_bateria, dicas=sorted(dicas))
    # atribuição de função
    melodicos = [i for i in infos.values() if not i['bateria']]
    for i in infos.values():
        if i['bateria']:
            i['funcao'] = 'bateria'
            i['motivo'] = 'canal 10/banco de bateria/nome'
    baixos = [i for i in melodicos if i['score_baixo'] >= 0.5]
    for i in baixos:
        i['funcao'] = 'baixo'
        i['motivo'] = 'score_baixo %.2f (família %s, pitch médio %.0f)' \
            % (i['score_baixo'], i['familia'], i['pitch_medio'])
    resto = [i for i in melodicos if 'funcao' not in i]
    resto.sort(key=lambda i: -i['notabilidade'])
    if resto:
        mel = resto[0]
        mel['funcao'] = 'melodia'
        mel['motivo'] = ('maior notabilidade %.2f (pitch médio %.0f, '
                         'velocity %.0f, família %s)'
                         % (mel['notabilidade'], mel['pitch_medio'],
                            mel['velocity_media'], mel['familia']))
        for i in resto[1:]:
            if (i['notabilidade'] >= 0.55 * mel['notabilidade']
                    and i['polifonia_media'] < 1.8
                    and not any(x.get('funcao') == 'contramelodia'
                                for x in infos.values())):
                i['funcao'] = 'contramelodia'
                i['motivo'] = 'segunda maior notabilidade %.2f' \
                    % i['notabilidade']
            elif 'arpejo' in i['dicas'] or (
                    i['densidade_notas_por_beat'] >= 3.5
                    and i['duracao_media_beats'] <= 0.35
                    and i['polifonia_media'] < 1.6):
                i['funcao'] = 'arpejo'
                i['motivo'] = 'denso e curto (%.1f notas/beat)' \
                    % i['densidade_notas_por_beat']
            elif i['familia'] in ('muted', 'dist', 'guitarra_limpa') \
                    or 'ritmica' in i['dicas']:
                i['funcao'] = 'ritmica'
                i['motivo'] = 'família rítmica %s' % i['familia']
            else:
                i['funcao'] = 'harmonia'
                i['motivo'] = ('polifonia média %.1f, família %s'
                               % (i['polifonia_media'], i['familia']))
    return infos


# ---------------------------------------------------------------------
# 4. Alocador de vozes (regras estilo Master System)
# ---------------------------------------------------------------------
# alvos: 0 FM1, 1 FM2, 2 FM3, 3 FM4, 4 FM5, 5 PCM1, 6 PCM2,
#        7 PSG1, 8 PSG2, 9 PSG3, 10 noise
NOMES_CANAL = ['FM1 melodia', 'FM2 contramelodia/harmonia',
               'FM3 harmonia', 'FM4 harmonia/ritmica', 'FM5 baixo',
               'PCM1 kick', 'PCM2 snare/tom', 'PSG1 apoio',
               'PSG2 apoio', 'PSG3 apoio', 'Noise hi-hat']
NOMES_CURTOS = ['FM1', 'FM2', 'FM3', 'FM4', 'FM5', 'PCM1', 'PCM2',
                'PSG1', 'PSG2', 'PSG3', 'NOI']
# Perfis de driver: o alocador é genérico, cada perfil declara os
# canais-alvo, a preferência por função e onde a bateria mora.
# Futuros exportadores (echo, xgm2, mdsdrv, fractal, gems) entram
# aqui com o mesmo contrato — ver docs/compatibilidade.md.
PERFIS = {
    'dualpcm': dict(
        descricao='DualPCM (Furnace): FM1-5 + PCM1/2 + PSG1-3 + noise',
        nomes=NOMES_CANAL, curtos=NOMES_CURTOS, chip_fm=0xBE,
        psg_lista=[7, 8, 9], noise_idx=10,
        pref={'melodia': [0, 1, 7, 8, 9, 2, 3],
              'baixo': [4, 9, 8, 7],
              'contramelodia': [1, 7, 8, 2, 9, 3],
              'arpejo': [3, 2, 7, 8, 9, 1],
              'ritmica': [3, 2, 1, 7, 8, 9]},
        harmonia_base=[1, 2, 3, 7, 8, 9],
        harmonia_extra_sem_baixo=[4],
        psg_alvos={7, 8, 9},
        # lista = alvos em ordem de preferência (fallback se o
        # primeiro estiver ocupado no mesmo passo)
        bateria_alvos={'kick': [5], 'snare': [6], 'clap': [6, 10],
                       'tom': [6], 'hat_fechado': [10],
                       'hat_aberto': [10], 'crash': [6, 10],
                       'ride': [10], 'perc': [9, 10],
                       'perc_noise': [10]}),
    'pcm': dict(
        descricao='PCM mono classico: FM1-5 + DAC (YM2612 canal 6) '
                  '+ PSG1-3 + noise, sem DualPCM',
        nomes=['FM1 melodia', 'FM2 contramelodia/harmonia',
               'FM3 harmonia', 'FM4 harmonia/ritmica', 'FM5 baixo',
               'PCM mono bateria', 'PSG1 arpejo/apoio',
               'PSG2 dobra/apoio', 'PSG3 baixo/apoio',
               'Noise hi-hat'],
        curtos=['FM1', 'FM2', 'FM3', 'FM4', 'FM5', 'PCM',
                'PSG1', 'PSG2', 'PSG3', 'NOI'],
        chip_fm=0x83, psg_lista=[6, 7, 8], noise_idx=9,
        pref={'melodia': [0, 1, 6, 7, 8, 2, 3],
              'baixo': [4, 8, 7, 6],
              'contramelodia': [1, 6, 7, 2, 8, 3],
              'arpejo': [3, 2, 6, 7, 8, 1],
              'ritmica': [3, 2, 1, 6, 7, 8]},
        harmonia_base=[1, 2, 3, 6, 7, 8],
        harmonia_extra_sem_baixo=[4],
        psg_alvos={6, 7, 8},
        # um PCM so: prioridade kick>snare>crash>clap>tom na
        # alocacao (ordenada por prioridade); hats/ride no noise
        bateria_alvos={'kick': [5], 'snare': [5], 'clap': [5, 9],
                       'tom': [5], 'hat_fechado': [9],
                       'hat_aberto': [9], 'crash': [5, 9],
                       'ride': [9], 'perc': [8, 9],
                       'perc_noise': [9]}),
    'smps': dict(
        descricao='SMPS Sonic 1: FM1-5 + DAC + PSG1/2 + PSG3 noise',
        chip_fm=None, psg_lista=[6, 7], noise_idx=8,
        nomes=['FM1 melodia', 'FM2 contramelodia/harmonia',
               'FM3 harmonia', 'FM4 harmonia/ritmica', 'FM5 baixo',
               'DAC bateria', 'PSG1 apoio', 'PSG2 apoio',
               'PSG3 noise hi-hat'],
        curtos=['FM1', 'FM2', 'FM3', 'FM4', 'FM5', 'DAC',
                'PSG1', 'PSG2', 'NOI'],
        pref={'melodia': [0, 1, 6, 7, 2, 3],
              'baixo': [4, 7, 6],
              'contramelodia': [1, 6, 7, 2, 3],
              'arpejo': [3, 2, 6, 7, 1],
              'ritmica': [3, 2, 1, 6, 7]},
        harmonia_base=[1, 2, 3, 6, 7],
        harmonia_extra_sem_baixo=[4],
        psg_alvos={6, 7},
        bateria_alvos={'kick': [5], 'snare': [5], 'clap': [5, 8],
                       'tom': [5], 'hat_fechado': [8],
                       'hat_aberto': [8], 'crash': [8],
                       'ride': [8], 'perc': [8],
                       'perc_noise': [8]}),
}


# ---------------------------------------------------------------------
# Bateria: mapa GM completo (notas 27-87) -> tipo Mega Drive.
# Nenhum descarte silencioso: toda nota de percussão vira um tipo
# com destino fixo e musical (ver README, tabela de tradução).
# tipo: kick=PCM1 fundação; snare/clap/tom/crash=PCM2 (crash cai p/
# noise se PCM2 ocupado); hat/ride/perc_noise=noise PSG;
# perc=blip PSG quadrado curto (cowbell/agogo/etc.) no PSG de apoio.
# prioridade em conflito: kick > snare > crash > clap > tom >
# hat aberto > hat fechado > ride > perc.
MAPA_BATERIA_GM = {
    27: ('perc_noise', 40, 'High Q'), 28: ('perc_noise', 40, 'Slap'),
    29: ('perc_noise', 40, 'Scratch push'),
    30: ('perc_noise', 40, 'Scratch pull'),
    31: ('perc', 45, 'Sticks'), 32: ('perc', 45, 'Square click'),
    33: ('perc', 45, 'Metronome click'),
    34: ('perc', 45, 'Metronome bell'),
    35: ('kick', 100, 'Bumbo acústico'), 36: ('kick', 100, 'Bumbo'),
    37: ('perc', 55, 'Side stick'), 38: ('snare', 95, 'Caixa acústica'),
    39: ('clap', 85, 'Palmas'), 40: ('snare', 95, 'Caixa elétrica'),
    41: ('tom', 75, 'Tom grave (chão)'), 42: ('hat_fechado', 65, 'Chimbal fechado'),
    43: ('tom', 75, 'Tom grave'), 44: ('hat_fechado', 63, 'Chimbal pedal'),
    45: ('tom', 75, 'Tom médio-grave'), 46: ('hat_aberto', 70, 'Chimbal aberto'),
    47: ('tom', 75, 'Tom médio'), 48: ('tom', 75, 'Tom médio-agudo'),
    49: ('crash', 90, 'Prato crash 1'), 50: ('tom', 75, 'Tom agudo'),
    51: ('ride', 60, 'Prato ride 1'), 52: ('crash', 88, 'Prato china'),
    53: ('ride', 62, 'Cúpula do ride'), 54: ('perc_noise', 50, 'Pandeirola'),
    55: ('crash', 86, 'Prato splash'), 56: ('perc', 58, 'Cowbell'),
    57: ('crash', 90, 'Prato crash 2'), 58: ('perc', 52, 'Vibraslap'),
    59: ('ride', 60, 'Prato ride 2'), 60: ('tom', 72, 'Bongo agudo'),
    61: ('tom', 72, 'Bongo grave'), 62: ('tom', 72, 'Conga abafada'),
    63: ('tom', 72, 'Conga aberta'), 64: ('tom', 72, 'Conga grave'),
    65: ('tom', 70, 'Timbale agudo'), 66: ('tom', 70, 'Timbale grave'),
    67: ('perc', 56, 'Agogô agudo'), 68: ('perc', 56, 'Agogô grave'),
    69: ('perc_noise', 50, 'Cabasa'), 70: ('perc_noise', 50, 'Maraca'),
    71: ('perc', 48, 'Apito curto'), 72: ('perc', 48, 'Apito longo'),
    73: ('perc_noise', 50, 'Guiro curto'), 74: ('perc_noise', 52, 'Guiro longo'),
    75: ('perc', 54, 'Claves'), 76: ('perc', 54, 'Bloco agudo'),
    77: ('perc', 54, 'Bloco grave'), 78: ('tom', 70, 'Cuíca abafada'),
    79: ('tom', 70, 'Cuíca aberta'), 80: ('perc', 52, 'Triângulo abafado'),
    81: ('perc', 54, 'Triângulo aberto'), 82: ('perc_noise', 50, 'Shaker'),
    83: ('perc', 52, 'Sino de trenó'), 84: ('perc', 52, 'Sino de árvore'),
    85: ('perc', 52, 'Castanhola'), 86: ('tom', 70, 'Surdo abafado'),
    87: ('tom', 70, 'Surdo aberto'),
}

GANHO_FUNCAO = {'melodia': 1.0, 'baixo': 0.95, 'contramelodia': 0.82,
                'harmonia': 0.72, 'arpejo': 0.75, 'ritmica': 0.80}
PRIORIDADE_FUNCAO = {'melodia': 100, 'baixo': 90, 'contramelodia': 80,
                     'harmonia': 60, 'ritmica': 50, 'arpejo': 40}


def _preferencia(funcao, indice_funcao, tem_baixo, perfil='dualpcm'):
    prof = PERFIS[perfil]
    if funcao in prof['pref']:
        return list(prof['pref'][funcao])
    # harmonia: cada fonte ganha uma "casa" rotacionada p/ o trio de
    # acordes ficar dedicado e estável na seção
    base = prof['harmonia_base']
    rot = indice_funcao % 3
    pref = base[rot:] + base[:rot]
    if not tem_baixo:
        pref = pref + prof['harmonia_extra_sem_baixo']
    return pref


def quantizar(midi):
    """Grade de semicolcheia: 4 linhas por beat."""
    ppq = midi['ppq']
    grid = ppq / 4.0
    erros_ms = []
    fora = 0
    ms_por_tick = midi['dominant_us'] / 1000.0 / ppq
    for n in midi['notes']:
        exato = n['start_tick'] / grid
        n['start_step'] = int(round(exato))
        erro_ticks = abs(n['start_tick'] - n['start_step'] * grid)
        erros_ms.append(erro_ticks * ms_por_tick)
        if erro_ticks > ppq / 48.0:  # além de ~fusa: triplet/32nd
            fora += 1
        fim = int(round(n['end_tick'] / grid))
        n['end_step'] = max(n['start_step'] + 1, fim)
    return dict(
        grade='semicolcheia (4 linhas/beat)',
        notas_fora_da_grade=fora,
        erro_max_ms=round(max(erros_ms) if erros_ms else 0.0, 2),
        erro_medio_ms=round(sum(erros_ms) / len(erros_ms), 3)
        if erros_ms else 0.0)


def _papel_acorde(pitch, pc_baixo):
    """Prioridade da nota dentro do acorde (terça > quinta > raiz)."""
    if pc_baixo is None:
        return 0
    intervalo = (pitch - pc_baixo) % 12
    if intervalo in (3, 4):
        return 20   # terça: define maior/menor
    if intervalo == 7:
        return 16   # quinta
    if intervalo == 0:
        return 6    # raiz (baixo já tem a fundamental)
    if intervalo in (10, 11, 2, 9):
        return 2    # extensões (7ª, 9ª, 6ª)
    return 0


def alocar(midi, infos, perfil='dualpcm'):
    prof = PERFIS[perfil]
    notas = midi['notes']
    tem_baixo = any(i.get('funcao') == 'baixo' for i in infos.values())
    # índice de cada fonte dentro da sua função (p/ rotação de casa)
    indice_funcao = {}
    contagem = Counter()
    for ch in sorted(infos):
        f = infos[ch].get('funcao', 'harmonia')
        indice_funcao[ch] = contagem[f]
        contagem[f] += 1
    # pc do baixo ativo por passo (p/ papel no acorde)
    baixo_por_passo = {}
    for n in notas:
        if infos[n['channel']].get('funcao') == 'baixo':
            for s in range(n['start_step'], n['end_step']):
                baixo_por_passo.setdefault(s, n['pitch'] % 12)
    # rank de voz dentro do onset da mesma fonte (pitch desc)
    grupos = defaultdict(list)
    for n in notas:
        if not infos[n['channel']]['bateria']:
            grupos[(n['start_step'], n['channel'])].append(n)
    for grupo in grupos.values():
        for rank, n in enumerate(
                sorted(grupo, key=lambda x: -x['pitch'])):
            n['voice_rank'] = rank
    melodicas = [n for n in notas if not infos[n['channel']]['bateria']]
    # solo de guitarra por trecho: canal classificado rítmica pelo
    # todo (power chords) pode virar SOLO num trecho — notas
    # agudas, velocity alta, quase monofônicas e sem a melodia
    # principal no compasso (Oversoul compassos 85-93: guitarra
    # dist velocity 127 sem sax; como rítmica caía no PSG
    # inaudível). Essas notas viram contramelodia FM com patch
    # de guitarra e prioridade sobre harmonia/arpejo.
    melodia_por_compasso = Counter(
        n['start_step'] // 16 for n in melodicas
        if infos[n['channel']].get('funcao') == 'melodia')
    solo_guitarra_notas = 0
    for n in melodicas:
        funcao = infos[n['channel']]['funcao']
        familia_nota = familia_do_programa(n.get('program') or 0)
        if funcao in ('ritmica', 'harmonia', 'arpejo') and \
                familia_nota in ('dist', 'guitarra_limpa',
                                 'muted', 'violao') and \
                n['pitch'] >= 65 and n['velocity'] >= 100 and \
                melodia_por_compasso.get(
                    n['start_step'] // 16, 0) <= 2:
            funcao = 'contramelodia'
            n['solo_guitarra'] = True
            solo_guitarra_notas += 1
        n['funcao'] = funcao
        # guitarra base (power chords) é instrumento em destaque,
        # não enchimento: prioridade acima da harmonia p/ garantir
        # FM (antes 60% das notas caíam em PSG quadrado e a
        # guitarra sumia — feedback do ouvido, Oversoul 29/12).
        n['guitarra'] = familia_nota in (
            'dist', 'guitarra_limpa', 'muted', 'violao')
        n['prioridade'] = (PRIORIDADE_FUNCAO[funcao]
                           + _papel_acorde(
                               n['pitch'],
                               baixo_por_passo.get(n['start_step']))
                           + n['velocity'] / 127.0 * 3
                           + (15 if n.get('solo_guitarra') else 0)
                           + (20 if n['guitarra'] and
                              funcao == 'ritmica' else 0))
    melodicas.sort(key=lambda n: (n['start_step'], -n['prioridade'],
                                  -n['pitch']))
    colocadas = []                 # notas alocadas (dicts novos)
    ativas = defaultdict(list)     # alvo -> colocadas recentes
    mapa_secao = {}                # (seção, canal fonte, rank) -> alvo
    descartes = Counter()
    truncadas = 0
    transpostas_psg = 0

    def conflitos(alvo, ini, fim):
        return [c for c in ativas[alvo]
                if c['start_step'] < fim and ini < c['end_step']]

    notas_mod_pcm = []
    for n in melodicas:
        ini, fim = n['start_step'], n['end_step']
        if n.get('mod_pcm') and perfil in ('dualpcm', 'pcm'):
            # sample melódico .mod decidido p/ PCM: toca o sample
            # de verdade num canal PCM (depois da bateria, que tem
            # prioridade de orçamento); SMPS cai no FM abaixo
            notas_mod_pcm.append(n)
            continue
        # duplicação exata já soando com prioridade >= : descarta
        dup = [c for alvo in range(len(prof['nomes']))
               for c in ativas[alvo]
               if c['pitch'] == n['pitch']
               and c['start_step'] < fim and ini < c['end_step']
               and c['prioridade'] >= n['prioridade']]
        if dup:
            descartes['duplicacao_exata'] += 1
            continue
        secao = ini // 64
        pref = _preferencia(n['funcao'], indice_funcao[n['channel']],
                            tem_baixo, perfil)
        if n.get('solo_guitarra'):
            # solo manda nos FM antes de qualquer PSG (PSG só
            # eco/dobra, nunca a voz principal do solo)
            pref = [0, 1, 2, 3] + [a for a in pref
                                    if a not in (0, 1, 2, 3)]
        elif n.get('guitarra') and n['funcao'] == 'ritmica':
            # guitarra base nos FM de harmonia/ritmica; PSG só se
            # todos os FM estiverem ocupados por prioridade maior
            pref = [3, 2, 1] + [a for a in pref
                                if a not in (3, 2, 1)]
        if n.get('forcar_psg') and prof['psg_lista']:
            # sample .mod de onda quadrada: PSG é a tradução
            # (baixo quadrado prefere o PSG de apoio grave)
            lista_psg = list(prof['psg_lista'])
            if n['funcao'] == 'baixo':
                lista_psg = lista_psg[::-1]
            pref = lista_psg + [
                p for p in pref if p not in prof['psg_lista']]
        mapeado = mapa_secao.get((secao, n['channel'],
                                  n.get('voice_rank', 0)))
        if n.get('solo_guitarra') or (
                n.get('guitarra') and mapeado in prof['psg_alvos']):
            mapeado = None  # casa antiga/PSG não vale p/ guitarra
        if mapeado is not None and mapeado in pref:
            pref = [mapeado] + [p for p in pref if p != mapeado]
        alvo_escolhido = None
        for alvo in pref:
            conf = conflitos(alvo, ini, fim)
            if not conf:
                alvo_escolhido = alvo
                break
            # voice-stealing só de prioridade menor, nunca melodia/baixo
            if all(c['prioridade'] < n['prioridade']
                   and c['funcao'] not in ('melodia', 'baixo')
                   for c in conf):
                for c in conf:
                    if c['start_step'] < ini:
                        c['end_step'] = ini
                        truncadas += 1
                    else:
                        c['removida'] = True
                        descartes['roubada_por_prioridade'] += 1
                ativas[alvo] = [c for c in ativas[alvo]
                                if not c.get('removida')]
                alvo_escolhido = alvo
                break
        if alvo_escolhido is None:
            descartes['polifonia_sem_canal'] += 1
            continue
        mapa_secao[(secao, n['channel'],
                    n.get('voice_rank', 0))] = alvo_escolhido
        pitch_out = n['pitch']
        if alvo_escolhido in prof['psg_alvos']:  # faixa do SN76489
            while pitch_out < 48:
                pitch_out += 12
                transpostas_psg += 1
            while pitch_out > 100:
                pitch_out -= 12
                transpostas_psg += 1
        pitch_out = max(12, min(108, pitch_out))
        colocada = dict(n)
        colocada.update(alvo=alvo_escolhido, pitch_out=pitch_out)
        colocadas.append(colocada)
        ativas[alvo_escolhido].append(colocada)
        # poda de ativas antigas
        for alvo in list(ativas):
            ativas[alvo] = [c for c in ativas[alvo]
                            if c['end_step'] > ini
                            and not c.get('removida')]
    colocadas = [c for c in colocadas if not c.get('removida')
                 and c['end_step'] > c['start_step']]

    # ---- bateria: tradução GM completa, distribuição fixa ----
    bateria = [n for n in notas if infos[n['channel']]['bateria']]
    hits = {}  # (alvo, passo) -> (prioridade, nota, tipo)
    # sample de programa (--sample-programa, ex. Impact Hit no
    # lugar do Orchestral Hit): prioridade no PCM, bateria cai
    # p/ fallback/noise no mesmo passo
    prioritarios = [n for n in notas_mod_pcm
                    if n.get('sample_prioritario')]
    notas_mod_pcm = [n for n in notas_mod_pcm
                     if not n.get('sample_prioritario')]
    mod_pcm_prioritarios = 0
    # canal reservado por 4 passos (0,44 s a 136 BPM) depois do
    # hit prioritário: kick/snare seguintes caem p/ fallback em
    # vez de cortar a cauda do sample (o próximo hit prioritário
    # pode redisparar, como no original)
    reserva_pcm = set()
    for n in prioritarios:
        alvos_pcm = [6, 5] if perfil == 'dualpcm' else [5]
        for alvo in alvos_pcm:
            chave = (alvo, n['start_step'])
            if chave not in hits:
                hits[chave] = (90, n, 'mod_pcm')
                mod_pcm_prioritarios += 1
                for passo_reserva in range(n['start_step'] + 1,
                                           n['start_step'] + 5):
                    reserva_pcm.add((alvo, passo_reserva))
                break
        else:
            descartes['mod_pcm_sem_canal'] += 1
    descartes_bat = Counter()
    sem_mapeamento = Counter()
    fallbacks = Counter()
    # ordena por prioridade p/ o fallback enxergar quem já ocupou
    def _prio_bat(n):
        return -MAPA_BATERIA_GM.get(n['pitch'], ('', 0, ''))[1]
    for n in sorted(bateria, key=_prio_bat):
        entrada = MAPA_BATERIA_GM.get(n['pitch'])
        if entrada is None:
            sem_mapeamento[n['pitch']] += 1
            descartes_bat['bateria_sem_mapeamento'] += 1
            continue
        tipo, prio, _nome = entrada
        alvos = prof['bateria_alvos'][tipo]
        if n.get('mod_pcm_idx') is not None and \
                perfil == 'dualpcm' and tipo in (
                    'hat_fechado', 'hat_aberto', 'ride',
                    'perc', 'perc_noise'):
            # sample .mod de verdade não toca no noise PSG: tenta
            # o PCM2 antes de cair p/ o noise genérico (hat/ride
            # ficam no noise: sample de hat é ruído, o noise PSG
            # traduz bem e libera o PCM2 p/ snare/sample melódico)
            if tipo in ('perc', 'perc_noise'):
                alvos = [6, prof['noise_idx']]
        colocado = False
        for i, alvo in enumerate(alvos):
            chave = (alvo, n['start_step'])
            if chave in reserva_pcm:
                continue
            if chave not in hits:
                hits[chave] = (prio, n, tipo)
                if i > 0:
                    fallbacks[tipo] += 1
                colocado = True
                break
        if not colocado and (alvos[0], n['start_step']) \
                in reserva_pcm and tipo in (
                    'kick', 'snare', 'tom', 'crash', 'clap'):
            # cauda do sample prioritário manda: a bateria vai
            # p/ o noise neste passo em vez de sumir/cortar
            chave_noise = (prof['noise_idx'], n['start_step'])
            if chave_noise not in hits:
                hits[chave_noise] = (prio, n, 'clap'
                                     if tipo != 'kick' else 'perc_noise')
                fallbacks[tipo] += 1
                colocado = True
        if not colocado:
            descartes_bat['bateria_conflito_mesmo_passo'] += 1
    # samples melódicos .mod no PCM: orçamento depois da bateria
    # (kick PCM1 e snare PCM2 vencem; conflito é registrado)
    mod_pcm_mantidas = mod_pcm_prioritarios
    for n in notas_mod_pcm:
        alvos_pcm = [6, 5] if perfil == 'dualpcm' else [5]
        colocado = False
        for alvo in alvos_pcm:
            chave = (alvo, n['start_step'])
            if chave not in hits:
                hits[chave] = (60, n, 'mod_pcm')
                colocado = True
                mod_pcm_mantidas += 1
                break
        if not colocado:
            descartes['mod_pcm_sem_canal'] += 1
    hits_bateria = [(alvo, passo, dados[1], dados[2])
                    for (alvo, passo), dados in sorted(hits.items())]
    stats = dict(
        perfil=perfil,
        notas_melodicas_entrada=len(melodicas),
        notas_melodicas_mantidas=len(colocadas) + mod_pcm_mantidas,
        notas_mod_pcm=mod_pcm_mantidas,
        notas_bateria_entrada=len(bateria),
        notas_bateria_mantidas=sum(
            1 for _a, _p, _n, t in hits_bateria
            if t != 'mod_pcm'),
        descartes=dict(descartes),
        descartes_bateria=dict(descartes_bat),
        bateria_sem_mapeamento={str(k): v for k, v in
                                sorted(sem_mapeamento.items())},
        notas_solo_guitarra=solo_guitarra_notas,
        notas_truncadas_por_stealing=truncadas,
        transposicoes_oitava_psg=transpostas_psg,
        por_canal_alvo=dict(Counter(prof['nomes'][c['alvo']]
                                    for c in colocadas)),
        mantidas_por_funcao=dict(Counter(c['funcao']
                                         for c in colocadas)),
        bateria_por_tipo=dict(Counter(t for _, _, _, t in hits_bateria)),
        bateria_fallbacks=dict(fallbacks),
        bateria_tradução=[dict(nota_gm=p,
                               nome=MAPA_BATERIA_GM[p][2],
                               tipo=MAPA_BATERIA_GM[p][0],
                               notas=cont)
                          for p, cont in sorted(Counter(
                              n['pitch'] for n in bateria).items())
                          if p in MAPA_BATERIA_GM])
    return colocadas, hits_bateria, stats



def ocupacao_canais(colocadas, hits, total_steps, perfil='dualpcm'):
    """% de passos ativos por canal (nota soando; bateria conta o
    passo do hit + decaimento curto). Mede canal parado."""
    prof = PERFIS[perfil]
    ativos = [set() for _ in prof['nomes']]
    for c in colocadas:
        for st in range(c['start_step'],
                        min(c['end_step'], total_steps)):
            ativos[c['alvo']].add(st)
    for alvo, passo, _n, tipo in hits:
        dur = 2 if tipo in ('kick', 'snare', 'tom', 'crash',
                            'clap') else 1
        for st in range(passo, min(passo + dur, total_steps)):
            if 0 <= alvo < len(ativos):
                ativos[alvo].add(st)
    return {prof['nomes'][i]: round(100.0 * len(ativos[i])
                                    / max(1, total_steps), 1)
            for i in range(len(ativos))}


def preencher_canais(colocadas, hits, total_steps, perfil='dualpcm',
                     dobra_baixo=False):
    """Todos os canais trabalhando, sem inventar nota fora do acorde.

    Preenche só vãos (nunca rouba canal, nunca sacrifica melodia/
    baixo): PSG1 arpeja a tríade vigente (raiz/terça/quinta do
    acorde que a fonte está tocando, lição Master System), PSG2
    dobra a melodia com atraso curto em oitava/volume baixo, PSG3
    dobra o baixo em quadrada grave quando pedido (guia pesado no
    grave ou PSG3 ocioso). Sem terça conhecida no acorde, não
    arpeja (qualidade maior/menor desconhecida). Cada nota criada
    leva 'preenchimento' e é contada na auditoria."""
    prof = PERFIS[perfil]
    psg = prof['psg_lista']
    if len(psg) < 3:
        return colocadas, dict(aplicado=False,
                               nota='perfil sem 3 PSG livres')
    ocupados = defaultdict(set)
    for c in colocadas:
        for st in range(c['start_step'], c['end_step']):
            ocupados[c['alvo']].add(st)
    for alvo, passo, _n, _t in hits:
        ocupados[alvo].add(passo)
    # acorde vigente por beat: pcs e raiz (baixo mais grave)
    def acorde_no(passo):
        pcs = set()
        raiz = None
        menor = None
        for c in colocadas:
            if c.get('preenchimento'):
                continue
            if c['start_step'] <= passo < c['end_step']:
                pcs.add(c['pitch'] % 12)
                if c['funcao'] == 'baixo' and (
                        menor is None or c['pitch'] < menor):
                    menor = c['pitch']
                    raiz = c['pitch'] % 12
        if raiz is None and pcs:
            raiz = min(pcs)
        return pcs, raiz
    novas = []
    contagem = Counter()
    base = dict(channel=-1, program=0, velocity=55, cc7=127,
                cc11=127, prioridade=1, voice_rank=0)
    # PSG1: arpejo da tríade nos vãos, passo a passo
    alvo_arp = psg[0]
    for passo in range(total_steps):
        if passo in ocupados[alvo_arp]:
            continue
        beat = (passo // 4) * 4
        pcs, raiz = acorde_no(beat)
        if raiz is None or len(pcs) < 2:
            continue
        if (raiz + 4) % 12 in pcs:
            terca = 4
        elif (raiz + 3) % 12 in pcs:
            terca = 3
        else:
            continue  # sem terça: qualidade desconhecida
        ciclo = [0, terca, 7, terca]
        pc = (raiz + ciclo[passo % 4]) % 12
        pitch = min((72 + ((pc - 72) % 12), 84 + ((pc - 84) % 12)),
                    key=lambda p: abs(p - 79))
        novas.append(dict(base, funcao='arpejo', alvo=alvo_arp,
                          pitch=pitch, pitch_out=pitch,
                          start_step=passo, end_step=passo + 1,
                          preenchimento=dict(
                              tipo='arpejo_triade_psg1',
                              variante='arpejo', volume=9)))
        ocupados[alvo_arp].add(passo)
        contagem['arpejo_triade_psg1'] += 1
    # PSG2: dobra/eco da melodia em oitava, volume baixo
    alvo_dobra = psg[1]
    for c in list(colocadas):
        if c['funcao'] != 'melodia':
            continue
        ini = c['start_step'] + 2
        fim = min(c['end_step'], ini + 4, total_steps)
        if fim - ini < 1 or ini >= total_steps:
            continue
        if any(st in ocupados[alvo_dobra]
               for st in range(ini, fim)):
            continue
        pitch = c['pitch_out'] + 12
        if pitch > 96:
            pitch = c['pitch_out']
        novas.append(dict(base, funcao='contramelodia',
                          alvo=alvo_dobra, pitch=pitch,
                          pitch_out=pitch, start_step=ini,
                          end_step=fim,
                          preenchimento=dict(
                              tipo='dobra_melodia_psg2',
                              variante='dobra', volume=8)))
        for st in range(ini, fim):
            ocupados[alvo_dobra].add(st)
        contagem['dobra_melodia_psg2'] += 1
    # PSG3: dobra quadrada do baixo (corpo), só em tempo de beat
    if dobra_baixo:
        alvo_baixo = psg[2]
        for c in list(colocadas):
            if c['funcao'] != 'baixo' or c['start_step'] % 4:
                continue
            ini = c['start_step']
            fim = min(c['end_step'], ini + 8, total_steps)
            if fim <= ini or any(st in ocupados[alvo_baixo]
                                 for st in range(ini, fim)):
                continue
            pitch = c['pitch_out']
            while pitch < 48:
                pitch += 12
            while pitch > 62:
                pitch -= 12
            novas.append(dict(base, funcao='baixo',
                              alvo=alvo_baixo, pitch=pitch,
                              pitch_out=pitch, start_step=ini,
                              end_step=fim,
                              preenchimento=dict(
                                  tipo='dobra_baixo_psg3',
                                  variante='baixo_psg',
                                  volume=10)))
            for st in range(ini, fim):
                ocupados[alvo_baixo].add(st)
            contagem['dobra_baixo_psg3'] += 1
    info = dict(aplicado=True, notas_criadas=sum(contagem.values()),
                por_tipo=dict(contagem),
                regras=['so preenche vao; nunca rouba canal nem '
                        'sacrifica melodia/baixo',
                        'arpejo so com terca conhecida no acorde '
                        'vigente da fonte',
                        'volumes PSG de preenchimento 8-10/15, '
                        'abaixo da melodia (sem estridencia)'])
    return colocadas + novas, info


def completude_triade(midi, infos, colocadas):
    """% de tempos fortes (cada beat) com tríade completa, antes/depois."""
    max_step = max([n['end_step'] for n in midi['notes']] or [0])

    def pcs_antes(passo):
        pcs = set()
        menor = None
        for n in midi['notes']:
            if infos[n['channel']]['bateria']:
                continue
            if n['start_step'] <= passo < n['end_step']:
                pcs.add(n['pitch'] % 12)
                if menor is None or n['pitch'] < menor:
                    menor = n['pitch']
        return pcs, (menor % 12 if menor is not None else None)

    def pcs_depois(passo):
        pcs = set()
        menor = None
        for c in colocadas:
            if c['start_step'] <= passo < c['end_step']:
                pcs.add(c['pitch'] % 12)
                if menor is None or c['pitch'] < menor:
                    menor = c['pitch']
        return pcs, (menor % 12 if menor is not None else None)

    def completa(pcs, raiz):
        if raiz is None:
            return False
        return ((raiz + 3) % 12 in pcs or (raiz + 4) % 12 in pcs) \
            and (raiz + 7) % 12 in pcs

    avaliados = antes = depois = 0
    for passo in range(0, max_step, 4):
        pcs_a, raiz_a = pcs_antes(passo)
        if len(pcs_a) < 3:
            continue  # sem acorde na fonte: não avalia
        avaliados += 1
        if completa(pcs_a, raiz_a):
            antes += 1
        pcs_d, _ = pcs_depois(passo)
        # mesma raiz da fonte nos dois lados: mede preservação do
        # acorde, não troca de fundamental pela alocação
        if completa(pcs_d, raiz_a):
            depois += 1
    pct = lambda x: round(100.0 * x / avaliados, 1) if avaliados else None
    return dict(tempos_fortes_avaliados=avaliados,
                triade_completa_antes_pct=pct(antes),
                triade_completa_depois_pct=pct(depois))


# ---------------------------------------------------------------------
# 5. Escritor .fur (generalizado do furnace_dualpcm.py validado)
# ---------------------------------------------------------------------

def _feature(code, data):
    return code + struct.pack('<H', len(data)) + data


# Operadores carrier por algoritmo OPN (índices 0..3 = OP1..OP4):
# o resto é modulador. Brilho do refinamento mexe no TL dos
# moduladores (TL menor = mais harmônicos = mais brilho), sem
# tocar nos carriers (volume/identidade do patch ficam).
_CARRIERS = {0: (3,), 1: (3,), 2: (3,), 3: (3,), 4: (1, 3),
             5: (1, 2, 3), 6: (1, 2, 3), 7: (0, 1, 2, 3)}


def _ins_fm(name, familia, brilho=0, fb_delta=0):
    alg, fb, ops = PATCHES[familia]
    if familia in PATCHES_CUSTOM:
        # patch da pessoa: identidade preservada (sem brilho do
        # refinamento por cima) e nome dela no instrumento
        name = 'FM ' + PATCHES_CUSTOM[familia]['nome']
        brilho = 0
    fb = max(0, min(7, fb + fb_delta))
    data = bytes([0xF4, (alg << 4) | fb, 0, 0x20])
    for idx in (0, 2, 1, 3):  # ordem interna OPN 1/3/2/4
        op = ops[idx]
        dt, mult, tl, ar, dr, d2r, sl, rr = op[:8]
        rs, ssg, am = (op[8:11] + (0, 0, 0))[:3] \
            if len(op) > 8 else (0, 0, 0)
        if idx not in _CARRIERS.get(alg, (3,)):
            tl = max(0, min(127, tl + brilho))
        data += bytes([(dt << 4) | mult, tl,
                       (rs << 6) | ar, (am << 7) | dr, d2r,
                       (sl << 4) | rr, ssg, 0])
    body = (struct.pack('<HH', 219, 1)
            + _feature(b'NA', name.encode() + b'\0')
            + _feature(b'FM', data)
            + _feature(b'LD', bytes([0, 0x20, 0x05, 0x50, 0x05,
                                     0xC0, 0x01]))
            + b'EN')
    return b'INS2' + struct.pack('<I', len(body)) + body


def _ins_sample(name, sample_idx):
    body = (struct.pack('<HH', 219, 4)
            + _feature(b'NA', name.encode() + b'\0')
            + _feature(b'SM', struct.pack('<HBB', sample_idx, 2, 0))
            + b'EN')
    return b'INS2' + struct.pack('<I', len(body)) + body


def _ins_psg(name, vol_seq):
    macro = bytes([0, len(vol_seq), 0xFF, 0xFF, 0, 1, 0, 1]) \
        + bytes(vol_seq) + b'\xff'
    body = (struct.pack('<HH', 219, 0)
            + _feature(b'NA', name.encode() + b'\0')
            + _feature(b'MA', struct.pack('<H', 8) + macro)
            + b'EN')
    return b'INS2' + struct.pack('<I', len(body)) + body


def _sample_block(name, u8, srate=SR_DAC):
    s8 = bytes((b - 128) & 0xFF for b in u8)
    body = (name.encode() + b'\0'
            + struct.pack('<III', len(s8), srate, srate)
            + bytes([8, 0, 0, 0])
            + struct.pack('<ii', -1, -1)
            + b'\0' * 16 + s8)
    return b'SMP2' + struct.pack('<I', len(body)) + body


def _pattern_block(channel, index, rows):
    """rows: tupla de 64 itens (note, ins, vol) ou
    (note, ins, vol, efeito, valor) ou None. Efeito usado:
    0x80 pan duro (0x00 esquerda, 0x80 centro, 0xFF direita;
    provado renderizando nota isolada e medindo L/R)."""
    data = bytearray()
    skip = 0

    def flush_skip():
        nonlocal skip
        while skip:
            if skip == 1:
                data.append(0)
                skip = 0
            else:
                n = min(skip, 129)
                data.append(0x80 | (n - 2))
                skip -= n

    for row in rows:
        if row is None:
            skip += 1
            continue
        flush_skip()
        note, ins, vol = row[0], row[1], row[2]
        efeito = row[3] if len(row) > 3 else None
        valor = row[4] if len(row) > 4 else None
        flags = 0x01 | 0x02
        if vol is not None:
            flags |= 0x04
        if efeito is not None:
            flags |= 0x08
        if valor is not None:
            flags |= 0x10
        data.append(flags)
        data.append(note)
        data.append(ins)
        if vol is not None:
            data.append(vol)
        if efeito is not None:
            data.append(efeito)
        if valor is not None:
            data.append(valor)
    flush_skip()
    data.append(0xFF)
    body = bytes([0, channel]) + struct.pack('<H', index) + b'\0' \
        + bytes(data)
    return b'PATN' + struct.pack('<I', len(body)) + body


# Volume de coluna do Furnace é EXPONENCIAL (~0,75 dB por unidade
# no FM/PCM, ~2 dB no PSG; medido 27/12/2026 renderizando notas
# isoladas). Mapear velocity linear p/ 18-127 jogava nota suave e
# bateria 10-40 dB abaixo do teto — foi por isso que a bateria da
# a bateria de uma balada lenta sumiu (kick pico -21 dBFS, noise RMS -70 dBFS).
# Agora cada função tem uma base alta e a velocity só modula
# ±~13 dB em volta dela, com piso audível.
VOL_BASE_FM = {'melodia': 124, 'baixo': 114, 'contramelodia': 112,
               'ritmica': 109, 'arpejo': 107, 'harmonia': 101}
VOL_BASE_PSG = {'melodia': 14, 'baixo': 13, 'contramelodia': 13,
                'ritmica': 12, 'arpejo': 12, 'harmonia': 11}


def _vol_fm(funcao, velocity, cc7=127, cc11=127):
    vel = velocity / 127.0
    vol = VOL_BASE_FM.get(funcao, 110) - round((1.0 - vel) * 16)
    vol -= round((1.0 - cc7 / 127.0) * 8)
    vol -= round((1.0 - cc11 / 127.0) * 8)
    return max(94, min(127, vol))


def _vol_psg(funcao, velocity):
    vel = velocity / 127.0
    return max(9, min(15, VOL_BASE_PSG.get(funcao, 11)
                      - round((1.0 - vel) * 3)))


def _sample_reforcado(u8, ganho=2.8, cauda=True):
    """Saturação nos samples de bateria + cauda de sustain.

    Feedback do ouvido: bateria sumia na mix (RMS 10+ dB abaixo da
    melodia, samples de 180-250 ms em balada lenta). Ganho de
    saturação maior sobe o RMS/corpo sem estourar o pico e a cauda
    (repetição do trecho final com decaimento) alonga o sustain
    percebido. ganho=1.7/cauda=False reproduz o comportamento
    anterior (--sem-reforco-pcm)."""
    out = bytearray()
    norm = math.tanh(ganho)
    for b in u8:
        x = (b - 128) / 128.0
        out.append(max(0, min(255,
                              round(128 + 127 * math.tanh(ganho * x)
                                    / norm))))
    if cauda and len(out) > 400:
        trecho = out[int(len(out) * 0.55):]
        for fator in (0.65, 0.40, 0.22):
            for b in trecho:
                out.append(max(0, min(255, round(
                    128 + (b - 128) * fator))))
    return bytes(out)


def montar_linhas(colocadas, hits_bateria, total_steps, ajustes=None,
                  perfil='dualpcm'):
    """Converte notas alocadas em linhas de pattern + instrumentos.

    Devolve também mix_info (ajustes de registro da harmonia).
    `ajustes` (refinamento contra o guia, opcional): brilho
    (delta de TL dos moduladores), fb_delta, vol_funcao
    {funcao: delta de coluna}, vol_psg_delta, vol_noise_delta,
    vol_bateria_delta, pan_por_canal_fonte {canal_midi:
    'esquerda'|'direita'}, pan_por_alvo {alvo: idem},
    eco_melodia {delay_passos, volume}. Sem ajustes, o .fur é
    idêntico ao de antes do refinamento (regressão)."""
    ajustes = ajustes or {}
    prof = PERFIS[perfil]
    n_canais = len(prof['nomes'])
    noise_idx = prof['noise_idx']
    psg_lista = prof['psg_lista']
    brilho = int(ajustes.get('brilho', 0))
    fb_delta = int(ajustes.get('fb_delta', 0))
    vol_funcao = ajustes.get('vol_funcao') or {}
    vol_psg_delta = int(ajustes.get('vol_psg_delta', 0))
    vol_noise_delta = int(ajustes.get('vol_noise_delta', 0))
    vol_bateria_delta = int(ajustes.get('vol_bateria_delta', 0))
    pan_canal = ajustes.get('pan_por_canal_fonte') or {}
    pan_alvo = ajustes.get('pan_por_alvo') or {}
    _PAN_VAL = {'esquerda': 0x00, 'centro': 0x80, 'direita': 0xFF}
    instrumentos = []
    registro = {}

    def ins_fm(familia):
        chave = ('fm', familia)
        if chave not in registro:
            registro[chave] = len(instrumentos)
            # guitarra não escurece com o brilho do refinamento:
            # a iteração de timbre mira o espectro da mix e já
            # enterrou a distorção (brilho +8 = modulador fraco)
            brilho_fam = min(brilho, 0) if familia in (
                'dist', 'solo_dist') else brilho
            instrumentos.append(_ins_fm('FM ' + familia, familia,
                                        brilho=brilho_fam,
                                        fb_delta=fb_delta))
        return registro[chave]

    def ins_psg(variante):
        chave = ('psg', variante)
        if chave not in registro:
            seqs = {'eco': [13, 12, 11, 10],
                    'sino': [14, 12, 10, 8, 7],
                    'pad': [11, 11, 10, 10],
                    'hat': [14, 11, 7, 0],
                    'hat_aberto': [15, 13, 11, 9, 6, 3, 0],
                    'ride': [13, 10, 7, 4, 0],
                    'perc': [14, 9, 4, 0],
                    'arpejo': [10, 10, 9, 9, 8],
                    'dobra': [9, 9, 8, 8],
                    'baixo_psg': [11, 11, 10, 10]}
            registro[chave] = len(instrumentos)
            instrumentos.append(_ins_psg('PSG ' + variante,
                                         seqs[variante]))
        return registro[chave]

    reforco_pcm = ajustes.get('reforco_pcm', True)
    samples = [_sample_reforcado(base64.b64decode(s),
                                 ganho=3.4 if reforco_pcm else 1.7,
                                 cauda=bool(reforco_pcm))
               for s in DRUM_B64]
    ins_kick = len(instrumentos)
    instrumentos.append(_ins_sample('Kick CounterGM (PCM1)', 0))
    ins_snare = len(instrumentos)
    instrumentos.append(_ins_sample('Snare CounterGM (PCM2)', 1))
    ins_tom = len(instrumentos)
    instrumentos.append(_ins_sample('Tom CounterGM (PCM2)', 2))

    # pitch da melodia por passo, p/ harmonia não competir no
    # mesmo registro (abaixa volume; pad/cordas/coro muito acima
    # desce uma oitava, registrado no mix_info)
    melodia_por_passo = {}
    for c in colocadas:
        if c['funcao'] == 'melodia':
            for s in range(c['start_step'], c['end_step']):
                melodia_por_passo[s] = max(
                    melodia_por_passo.get(s, 0), c['pitch_out'])
    mix_info = dict(harmonia_volume_reduzido_registro=0,
                    harmonia_oitava_descida=0,
                    pan_notas=0, eco_melodia_notas=0)
    if ajustes:
        mix_info['ajustes_refinamento'] = {
            k: v for k, v in ajustes.items()
            if k not in ('pan_por_canal_fonte', 'vocal',
                         'mod_samples')}
        if pan_canal:
            mix_info['ajustes_refinamento']['pan_por_canal_fonte'] = {
                str(k): v for k, v in sorted(pan_canal.items())}
    linhas = [dict() for _ in range(n_canais)]
    linhas_onset = {}
    # solo de guitarra: presença de melodia, não de contramelodia.
    # Feedback do ouvido (Oversoul 29/12/2026): solo já em FM mas
    # inaudível na mix — patch 'dist' é 1 carrier TL18 e a base de
    # volume da contramelodia (112-2) fica ~10 dB abaixo da melodia.
    # Solo usa patch 'lead' (2 carriers, ataque/harmônicos), volume
    # no teto, centro, e o acompanhamento abaixa (ducking leve)
    # nos compassos do solo p/ ele sentar na frente.
    solo_passos = set()
    for c in colocadas:
        if c.get('solo_guitarra'):
            solo_passos.update(range(c['start_step'],
                                     c['end_step']))
    mix_info['solo_guitarra_presenca'] = dict(
        notas=sum(1 for c in colocadas if c.get('solo_guitarra')),
        patch='solo_dist', volume_coluna=127, pan='centro',
        ducking_acompanhamento_colunas_fm=20,
        ducking_acompanhamento_colunas_psg=5,
        dobra_fm='mesma altura + oitava acima, volume 127',
        dobra_psg='oitava acima, volume 15',
        notas_acompanhamento_rebaixadas=0,
        dobras_psg=0, dobras_fm=0)
    mix_info['guitarra_base_presenca'] = dict(
        notas=sum(1 for c in colocadas
                  if c.get('guitarra') and c['funcao'] == 'ritmica'),
        notas_fm=sum(1 for c in colocadas
                     if c.get('guitarra')
                     and c['funcao'] == 'ritmica' and c['alvo'] <= 4),
        patch='dist (2 carriers, feedback 7)',
        volume_piso_coluna=118)
    for c in colocadas:
        alvo = c['alvo']
        familia = c.get('familia_mod') or \
            familia_do_programa(c['program'])
        if c['funcao'] == 'melodia' and familia == 'dist':
            familia = 'lead'  # presença da melodia sobre a base
        if c.get('solo_guitarra') and familia in (
                'dist', 'guitarra_limpa', 'muted', 'violao'):
            familia = 'solo_dist'  # solo na frente, dist que corta
        familia = _familia_efetiva(c['funcao'], familia)
        pitch_out = c['pitch_out']
        reducao = 0
        if c['funcao'] in ('harmonia', 'contramelodia', 'arpejo') \
                and not c.get('solo_guitarra'):
            mel = melodia_por_passo.get(c['start_step'])
            if mel is not None and pitch_out > mel + 12 and familia in (
                    'pad', 'coro', 'cordas', 'cordas_ensemble',
                    'fx_synth'):
                pitch_out -= 12
                mix_info['harmonia_oitava_descida'] += 1
            elif mel is not None and pitch_out > mel + 4:
                reducao = 7
                mix_info['harmonia_volume_reduzido_registro'] += 1
        # ducking forte: acompanhamento abaixa de verdade nos
        # passos do solo (ducking leve de 8 colunas não bastou no
        # ouvido: piano/brass/guitarra base mascaravam o solo).
        # Vale p/ nota que sobrepõe o solo, não só a que começa
        # nele; baixo abaixa pouco, melodia abaixa médio.
        duck = 0
        if solo_passos and not c.get('solo_guitarra') and \
                any(p in solo_passos for p in range(
                    c['start_step'], c['end_step'])):
            if c['funcao'] in ('harmonia', 'ritmica', 'arpejo',
                               'contramelodia'):
                duck = 20 if alvo <= 4 else 5
            elif c['funcao'] == 'melodia':
                duck = 12 if alvo <= 4 else 3
            elif c['funcao'] == 'baixo':
                duck = 6 if alvo <= 4 else 2
            mix_info['solo_guitarra_presenca'][
                'notas_acompanhamento_rebaixadas'] += 1
        if alvo <= 4:
            ins = ins_fm(familia)
            delta = int(vol_funcao.get(c['funcao'], 0))
            vol = max(78 if duck else 90 if delta >= 0 else 86, min(127, _vol_fm(
                c['funcao'], c['velocity'], c['cc7'], c['cc11'])
                - reducao + delta - duck))
            if c.get('solo_guitarra'):
                vol = 127  # teto: solo é a melodia do trecho
            elif c.get('guitarra') and c['funcao'] == 'ritmica':
                # guitarra base na frente do acompanhamento
                # (piso mesmo após refinamento/vocal rebaixarem)
                piso = 114 if (ajustes.get('vocal') or {}).get(
                    'chunks') else 118
                # durante o solo o piso cai junto com o ducking:
                # guitarra base no piso anulava o ducking e
                # mascarava o solo com o mesmo timbre de distorção
                vol = max(piso - duck, vol)
        elif c.get('preenchimento'):
            variante = c['preenchimento']['variante']
            ins = ins_psg(variante)
            vol = max(7, min(13, c['preenchimento']['volume']
                             + vol_psg_delta - duck))
        else:
            variante = ('sino' if familia in ('sino', 'harpa',
                                              'celesta', 'marimba')
                        else 'pad' if familia in ('pad', 'coro',
                        'cordas', 'cordas_ensemble', 'fx_synth')
                        else 'eco')
            ins = ins_psg(variante)
            vol = max(8, min(15, _vol_psg(c['funcao'],
                                           c['velocity'])
                             - (2 if reducao else 0)
                             + vol_psg_delta - duck))
            if c.get('solo_guitarra') or (
                    c.get('guitarra') and c['funcao'] == 'ritmica'):
                vol = 15  # guitarra que sobrou no PSG, no teto
        linha = (pitch_out + 48, ins, vol)
        if alvo <= 4 and not c.get('solo_guitarra') and not (
                c.get('guitarra') and c['funcao'] == 'ritmica'):
            # guitarra base no centro: pan duro de um lado só
            # some em caixa mono/fone um lado
            pan = pan_canal.get(c.get('channel'),
                                pan_alvo.get(alvo))
            if pan in ('esquerda', 'direita'):
                linha = (pitch_out + 48, ins, vol, 0x80,
                         _PAN_VAL[pan])
                mix_info['pan_notas'] += 1
        linhas[alvo][c['start_step']] = linha
        linhas_onset[(alvo, c['start_step'])] = linha
        fim = c['end_step']
        if fim < total_steps and fim not in linhas[alvo]:
            linhas[alvo][fim] = (180, ins, None)
    # onset manda sobre note-off no mesmo passo (a linha já foi
    # escrita no passe principal; aqui só repõe se um note-off
    # posterior a tiver apagado, preservando pan/ajustes)
    for (alvo, passo), linha in linhas_onset.items():
        if linhas[alvo].get(passo, (0,))[0] == 180:
            linhas[alvo][passo] = linha
    # eco curto da melodia no PSG de apoio (refinamento: só se o
    # guia for reverberante; volume baixo, canal livre, sem lama)
    eco = ajustes.get('eco_melodia') or {}
    _voc = ajustes.get('vocal') or {}
    _comp_vocal = set(_voc.get('chunks') or {})
    _steps_vocal = int(_voc.get('steps_compasso') or 16)
    if eco:
        delay = int(eco.get('delay_passos', 2))
        vol_eco = int(eco.get('volume', 9))
        ocupados = {a: set(linhas[a]) for a in psg_lista}
        ins_eco = ins_psg('eco')
        for c in colocadas:
            if c['funcao'] != 'melodia':
                continue
            if c['end_step'] - c['start_step'] < 2:
                continue
            passo = c['start_step'] + delay
            if passo >= total_steps:
                continue
            if passo // _steps_vocal in _comp_vocal:
                continue  # eco da melodia não compete com a voz
            for alvo_eco in psg_lista:
                if passo not in ocupados[alvo_eco]:
                    linhas[alvo_eco][passo] = (
                        max(60, min(156, c['pitch_out'] + 48)),
                        ins_eco, vol_eco)
                    ocupados[alvo_eco].add(passo)
                    fim_eco = min(total_steps, passo + 2)
                    if fim_eco not in linhas[alvo_eco]:
                        linhas[alvo_eco][fim_eco] = (180, ins_eco,
                                                     None)
                        ocupados[alvo_eco].add(fim_eco)
                    mix_info['eco_melodia_notas'] += 1
                    break
    # dobras FM do solo: mesma altura (corpo/fundamental) E uma
    # oitava acima (corta a mix), canais FM livres pela nota
    # inteira, volume no teto. Só a oitava afinava o solo (banda
    # 250-1000 Hz -4,7 dB no stem, medido 29/12/2026); só a mesma
    # altura não separava do acompanhamento.
    if solo_passos:
        ins_dobra_fm = ins_fm('solo_dist')
        for c in colocadas:
            if not c.get('solo_guitarra'):
                continue
            ini, fim = c['start_step'], min(c['end_step'],
                                            total_steps)
            if fim <= ini:
                continue
            usados = {c['alvo']}
            for desloc in (48, 60):
                for alvo_dobra in (1, 2, 3, 0):
                    if alvo_dobra in usados:
                        continue
                    if any(p in linhas[alvo_dobra]
                           for p in range(ini, fim)):
                        continue
                    linhas[alvo_dobra][ini] = (
                        max(60, min(156, c['pitch_out'] + desloc)),
                        ins_dobra_fm, 127)
                    if fim < total_steps and \
                            fim not in linhas[alvo_dobra]:
                        linhas[alvo_dobra][fim] = (
                            180, ins_dobra_fm, None)
                    usados.add(alvo_dobra)
                    mix_info['solo_guitarra_presenca'][
                        'dobras_fm'] += 1
                    break
    # dobra PSG audível do solo de guitarra (mesma altura, volume
    # 12/15, só em canal livre pela nota inteira): reforça o ataque
    # do solo sem virar a voz principal — o FM lead manda.
    if solo_passos and psg_lista:
        ins_dobra = ins_psg('eco')
        for c in colocadas:
            if not c.get('solo_guitarra'):
                continue
            ini, fim = c['start_step'], min(c['end_step'],
                                            total_steps)
            if fim <= ini:
                continue
            for alvo_dobra in psg_lista:
                if any(p in linhas[alvo_dobra]
                       for p in range(ini, fim)):
                    continue
                linhas[alvo_dobra][ini] = (
                    max(60, min(156, c['pitch_out'] + 60)),
                    ins_dobra, 15)
                if fim < total_steps and \
                        fim not in linhas[alvo_dobra]:
                    linhas[alvo_dobra][fim] = (180, ins_dobra,
                                               None)
                mix_info['solo_guitarra_presenca'][
                    'dobras_psg'] += 1
                break

    def _vol_pcm(base):
        return max(100, min(127, base + vol_bateria_delta))

    def _vol_noise(base):
        return max(8, min(15, base + vol_noise_delta
                          + (1 if reforco_pcm else 0)))

    # samples .mod de verdade no PCM (tradutor sample->instrumento):
    # instrumento por sample, nota 108 = taxa nativa de 13.750 Hz,
    # pitch da nota desloca a reprodução como no tracker
    mod_samples = ajustes.get('mod_samples') or []
    mod_blocks = []
    ins_mod = {}

    def _ins_mod(idx):
        if idx not in ins_mod:
            info_s = mod_samples[idx]
            ins_mod[idx] = len(instrumentos)
            instrumentos.append(_ins_sample(
                info_s['nome'], len(samples) + len(mod_blocks)))
            mod_blocks.append(_sample_block(
                'mod%d' % (idx + 1), info_s['u8'],
                srate=SR_PCM_MOD))
        return ins_mod[idx]

    mix_info['mod_pcm_notas'] = 0
    for alvo, passo, n, tipo in hits_bateria:
        vel = n['velocity'] / 127.0
        if n.get('mod_pcm_idx') is not None and mod_samples \
                and alvo != noise_idx:
            # bateria .mod: reproduz na razão do período escrito
            # (drum em C-3 toca no dobro da taxa, como no tracker)
            nota_mod = max(60, min(156, 108 + n.get(
                'mod_rel_periodo', 0)))
            if tipo == 'mod_pcm':
                nota_mod = max(60, min(156, round(
                    108 + n['pitch']
                    - mod_samples[n['mod_pcm_idx']]
                    .get('nota_base', 48))))
            vol_mod = 127 if n.get('sample_prioritario') \
                else _vol_pcm(round(118 + 9 * vel))
            linhas[alvo][passo] = (
                nota_mod, _ins_mod(n['mod_pcm_idx']), vol_mod)
            mix_info['mod_pcm_notas'] += 1
        elif tipo == 'kick':
            linhas[alvo][passo] = (108, ins_kick,
                                   _vol_pcm(round((124 if reforco_pcm else 119) + (3 if reforco_pcm else 8) * vel)))
        elif tipo == 'snare':
            linhas[alvo][passo] = (108, ins_snare,
                                   _vol_pcm(round((122 if reforco_pcm else 117) + (5 if reforco_pcm else 10) * vel)))
        elif tipo == 'clap':
            if alvo == noise_idx:  # fallback noise
                linhas[alvo][passo] = (134, ins_psg('hat_aberto'),
                                       _vol_noise(round(13 + 2 * vel)))
            else:
                linhas[alvo][passo] = (112, ins_snare,
                                       _vol_pcm(round((121 if reforco_pcm else 115) + (6 if reforco_pcm else 10) * vel)))
        elif tipo == 'tom':
            nota = max(96, min(120, 108 + (n['pitch'] - 47)))
            linhas[alvo][passo] = (nota, ins_tom,
                                   _vol_pcm(round((120 if reforco_pcm else 113) + (7 if reforco_pcm else 11) * vel)))
        elif tipo == 'crash':
            if alvo == noise_idx:  # fallback noise aberto longo
                linhas[alvo][passo] = (136, ins_psg('hat_aberto'),
                                       _vol_noise(round(13 + 2 * vel)))
            else:  # PCM2: sample de snare grave = corpo do crash
                linhas[alvo][passo] = (100, ins_snare,
                                       _vol_pcm(round((121 if reforco_pcm else 115) + (6 if reforco_pcm else 11) * vel)))
        elif tipo == 'hat_fechado':
            linhas[alvo][passo] = (126, ins_psg('hat'),
                                   _vol_noise(round(12 + 3 * vel)))
        elif tipo == 'hat_aberto':
            linhas[alvo][passo] = (138, ins_psg('hat_aberto'),
                                   _vol_noise(round(13 + 2 * vel)))
        elif tipo == 'ride':
            linhas[alvo][passo] = (130, ins_psg('ride'),
                                   _vol_noise(round(12 + 2 * vel)))
        elif tipo == 'perc_noise':
            linhas[alvo][passo] = (132, ins_psg('hat'),
                                   _vol_noise(round(12 + 3 * vel)))
        elif tipo == 'perc':
            if passo in linhas[alvo] and linhas[alvo][passo][0] != 180:
                if passo in linhas[noise_idx] and \
                        linhas[noise_idx][passo][0] != 180:
                    continue
                alvo = noise_idx
            # blip quadrado curto no PSG de apoio (cowbell etc.)
            nota = max(108, min(150, 96 + n['pitch']))
            ins = ins_psg('perc')
            linhas[alvo][passo] = (nota, ins, _vol_noise(round(12 + 3 * vel)))
            if passo + 1 < total_steps \
                    and passo + 1 not in linhas[alvo]:
                linhas[alvo][passo + 1] = (180, ins, None)
    # camadas de reforço da bateria (só em canal livre no passo;
    # nunca rouba melodia/baixo nem corta nota sustentada):
    # kick ganha corpo FM (sine drop) ou quadrada PSG grave;
    # snare ganha noise curto se o noise estiver livre.
    mix_info['reforco_pcm'] = dict(aplicado=bool(reforco_pcm),
                                   kick_fm=0, kick_psg=0,
                                   snare_noise=0)
    if reforco_pcm:
        ativos = defaultdict(set)
        for c in colocadas:
            for st in range(c['start_step'], c['end_step']):
                ativos[c['alvo']].add(st)
        ins_kick_fm = ins_fm('kick_fm')
        for _alvo, passo, _n, tipo in hits_bateria:
            if tipo == 'kick':
                feito = False
                for alvo_camada in (3, 2, 1):
                    if passo not in ativos[alvo_camada] and \
                            passo not in linhas[alvo_camada]:
                        linhas[alvo_camada][passo] = (
                            84, ins_kick_fm, 121)
                        if passo + 1 < total_steps and \
                                passo + 1 not in linhas[alvo_camada]:
                            linhas[alvo_camada][passo + 1] = (
                                180, ins_kick_fm, None)
                        ativos[alvo_camada].add(passo)
                        mix_info['reforco_pcm']['kick_fm'] += 1
                        feito = True
                        break
                if not feito and psg_lista:
                    alvo_camada = psg_lista[-1]
                    if passo not in ativos[alvo_camada] and \
                            passo not in linhas[alvo_camada]:
                        ins = ins_psg('perc')
                        linhas[alvo_camada][passo] = (84, ins, 12)
                        if passo + 1 < total_steps and \
                                passo + 1 not in linhas[alvo_camada]:
                            linhas[alvo_camada][passo + 1] = (
                                180, ins, None)
                        ativos[alvo_camada].add(passo)
                        mix_info['reforco_pcm']['kick_psg'] += 1
            elif tipo in ('snare', 'clap'):
                if passo not in linhas[noise_idx]:
                    linhas[noise_idx][passo] = (
                        134, ins_psg('hat_aberto'), 14)
                    mix_info['reforco_pcm']['snare_noise'] += 1
    # vocal opcional no PCM2 (--vocal): um sample por compasso com
    # voz, disparado no início do compasso na nota 108 (taxa nativa
    # de 13.750 Hz do DualPCM, calibrado renderizando a prova).
    # A melodia FM já foi substituída antes, em _aplicar_vocal.
    vocal = ajustes.get('vocal') or {}
    vocal_blocks = []
    mix_info['vocal_notas'] = 0
    if vocal.get('chunks'):
        canal_vocal = int(vocal.get('canal', 6))
        steps_compasso = int(vocal['steps_compasso'])
        for compasso in sorted(vocal['chunks']):
            passo = compasso * steps_compasso
            if passo >= total_steps:
                continue
            ins = len(instrumentos)
            instrumentos.append(_ins_sample(
                'Vocal PCM2 compasso %d' % (compasso + 1),
                len(samples) + len(mod_blocks)
                + len(vocal_blocks)))
            vocal_blocks.append(_sample_block(
                'vocal%d' % (compasso + 1),
                vocal['chunks'][compasso], srate=SR_VOCAL))
            linhas[canal_vocal][passo] = (108, ins, 127)
            fim = passo + steps_compasso
            if fim < total_steps and \
                    fim not in linhas[canal_vocal]:
                linhas[canal_vocal][fim] = (180, ins, None)
            mix_info['vocal_notas'] += 1
    sample_blocks = [_sample_block(n, s) for n, s in
                     zip(['kick', 'snare', 'tom'], samples)]
    sample_blocks += mod_blocks
    sample_blocks += vocal_blocks
    return linhas, instrumentos, sample_blocks, mix_info


def build_fur(titulo, bpm, total_steps, linhas, instrumentos,
              sample_blocks, comentario, perfil='dualpcm'):
    assert total_steps % 64 == 0
    prof = PERFIS[perfil]
    n_orders = total_steps // 64
    n_chan = len(prof['nomes'])
    # patterns com deduplicação por canal
    patterns = []
    orders = []
    for c in range(n_chan):
        vistos = {}
        ordem_canal = []
        for o in range(n_orders):
            rows = tuple(linhas[c].get(o * 64 + r) for r in range(64))
            if rows not in vistos:
                vistos[rows] = len(vistos)
                patterns.append(_pattern_block(c, vistos[rows], rows))
            ordem_canal.append(vistos[rows])
        if max(ordem_canal) > 255:
            raise ValueError('patterns demais no canal %d' % c)
        orders.append(bytes(ordem_canal))
    flag = b'FLAG' + struct.pack('<I', 13) + b'clockSel=0\n\0'
    flag2_body = b'chipType=0\nclockSel=0\nnoEasyNoise=true\n\0'
    flag2 = b'FLAG' + struct.pack('<I', len(flag2_body)) + flag2_body
    adirs = []
    for _ in range(3):
        body = struct.pack('<I', 1) + b'\0' + struct.pack('<H', 0)
        adirs.append(b'ADIR' + struct.pack('<I', len(body)) + body)

    # speed 6, linha = semicolcheia. Fator 2 calibrado empiricamente
    # no Furnace 0.6.8.3 com virtual tempo 150/150: sem ele o render
    # sai com metade do andamento (duração dobrada, medido 27/12).
    tps = bpm * 4 / 60 * 6 * 2
    info = bytearray()
    info += bytes([1, 6, 6, 1])
    info += struct.pack('<f', tps)
    info += struct.pack('<HH', 64, n_orders)
    info += bytes([4, 16])
    info += struct.pack('<HHH', len(instrumentos), 0,
                        len(sample_blocks))
    info += struct.pack('<I', len(patterns))
    chips = bytearray(32)
    chips[0] = prof['chip_fm']  # 0xBE DualPCM (7ch) ou 0x83 YM2612 (6ch, DAC mono)
    chips[1] = 0x03  # SN76489, 4 canais (PSG1-3 + noise)
    info += chips
    info += b'\0' * 64
    flag_ptrs_pos = len(info)
    info += b'\0' * 128
    info += titulo.encode() + b'\0'
    info += AUTOR.encode() + b'\0'
    info += struct.pack('<f', 440.0)
    info += bytes([0, 2, 0, 1, 1, 0, 0, 0, 1, 1,
                   0, 0, 1, 0, 1, 0, 0, 0, 0, 0])
    ptrs_pos = len(info)
    info += b'\0' * (4 * (len(instrumentos) + len(sample_blocks)
                          + len(patterns)))
    for c in range(n_chan):
        info += orders[c]
    info += bytes([1] * n_chan)
    info += b'\0' * n_chan
    info += b'\0' * n_chan
    for n in prof['nomes']:
        info += n.encode() + b'\0'
    for n in prof['curtos']:
        info += n.encode() + b'\0'
    info += comentario.encode() + b'\0'
    info += struct.pack('<f', 0.65)      # master volume (sem clipping)
    info += bytes([0, 0, 0, 1, 1, 0, 0, 1, 0, 0, 0, 1, 0, 3,
                   1, 0, 0, 0, 1, 0, 1, 1, 1, 1, 0, 1, 0, 1])
    info += struct.pack('<HH', 150, 150)
    info += b'\0\0'
    info += b'\0' * 4
    info += SISTEMA.encode() + b'\0\0\0\0\0\0'
    info += struct.pack('<fff', 0.9, 0.0, 0.0)   # YM2612
    info += struct.pack('<fff', 0.5, 0.0, 0.0)   # SN76489 apoio audível
    info += struct.pack('<I', 0)
    info += bytes([1])
    info += b'\0' * 8
    info += bytes([2, 6, 6]) + b'\0' * 14
    info += bytes([0])
    adir_ptrs_pos = len(info)
    info += b'\0' * 12

    header_len = 32
    info_block_len = 8 + len(info)
    offset = header_len + info_block_len
    blocks = []
    flag_ptr = offset
    blocks.append(flag)
    offset += len(flag)
    flag2_ptr = offset
    blocks.append(flag2)
    offset += len(flag2)
    adir_ptrs = []
    for a in adirs:
        adir_ptrs.append(offset)
        blocks.append(a)
        offset += len(a)
    ptrs = []
    for b in instrumentos + sample_blocks + patterns:
        ptrs.append(offset)
        blocks.append(b)
        offset += len(b)
    info_b = bytearray(info)
    struct.pack_into('<I', info_b, flag_ptrs_pos, flag_ptr)
    struct.pack_into('<I', info_b, flag_ptrs_pos + 4, flag2_ptr)
    for i, p in enumerate(ptrs):
        struct.pack_into('<I', info_b, ptrs_pos + 4 * i, p)
    for i, p in enumerate(adir_ptrs):
        struct.pack_into('<I', info_b, adir_ptrs_pos + 4 * i, p)
    info_block = b'INFO' + struct.pack('<I', len(info_b)) + bytes(info_b)
    header = b'-Furnace module-' + struct.pack('<HHI', 219, 0, 32) \
        + b'\0' * 8
    return zlib.compress(header + info_block + b''.join(blocks))


def contar_notas_fur(path):
    """Conta onsets nos patterns do .fur (validação independente)."""
    raw = zlib.decompress(open(path, 'rb').read())
    total = 0
    pos = 0
    while True:
        idx = raw.find(b'PATN', pos)
        if idx < 0:
            break
        size = struct.unpack('<I', raw[idx + 4:idx + 8])[0]
        data = raw[idx + 8 + 5:idx + 8 + size]  # pula subson/canal/idx
        i = 0
        while i < len(data):
            b = data[i]
            i += 1
            if b == 0xFF:
                break
            if b == 0 or b & 0x80:
                continue
            if b & 0x01:
                note = data[i]
                i += 1
                if note < 180:
                    total += 1
            if b & 0x02:
                i += 1
            if b & 0x04:
                i += 1
            if b & 0x08:  # efeito 0
                i += 1
            if b & 0x10:  # valor do efeito 0
                i += 1
            if b & 0x20:  # efeito 1 (não usado; por segurança)
                i += 1
            if b & 0x40:  # valor do efeito 1
                i += 1
        pos = idx + 8 + size
    return total


# ---------------------------------------------------------------------
# 6. Exports (Furnace + ffmpeg) e validação de áudio
# ---------------------------------------------------------------------

def _candidatos_furnace():
    sistema = platform.system()
    if sistema == 'Windows':
        return [r'C:\Program Files\Furnace\furnace.exe',
                r'C:\Program Files (x86)\Furnace\furnace.exe',
                os.path.expanduser(r'~\AppData\Local\Furnace\furnace.exe')]
    if sistema == 'Darwin':
        return ['/Applications/Furnace.app/Contents/MacOS/Furnace',
                os.path.expanduser('~/Applications/Furnace.app/Contents/MacOS/Furnace')]
    return [os.path.expanduser('~/workspace/tools/furnace/furnace'),
            '/usr/local/bin/furnace', '/opt/furnace/furnace']


def _achar_ferramenta(nome, flag=None, env=None, candidatos=()):
    """Localiza Furnace/ffmpeg: flag > variável de ambiente > PATH >
    locais comuns do SO. Devolve None se não achar (export opcional)."""
    if flag:
        if os.path.exists(flag):
            return flag
        raise RuntimeError('%s não encontrado em: %s' % (nome, flag))
    if env and os.environ.get(env) and os.path.exists(os.environ[env]):
        return os.environ[env]
    for cand in [shutil.which(nome), shutil.which(nome.capitalize()),
                 shutil.which(nome + '.exe')]:
        if cand:
            return cand
    for cand in candidatos:
        if cand and os.path.exists(cand):
            return cand
    return None


def _rodar(cmd):
    r = subprocess.run(cmd, stdout=subprocess.DEVNULL,
                       stderr=subprocess.PIPE, text=True)
    if r.returncode != 0:
        raise RuntimeError('falhou: %s\n%s' % (' '.join(cmd),
                                               r.stderr[-2000:]))
    return r


def exportar(fur_path, base, amostra_seg=60, furnace=None, ffmpeg=None):
    """Exports opcionais via Furnace/ffmpeg. Sem Furnace, levanta
    RuntimeError com instrução clara (o .fur já foi gerado). Sem
    ffmpeg, entrega wav/vgm/vgz e avisa que mp3/flac ficaram de fora."""
    furnace_bin = _achar_ferramenta('furnace', furnace, 'FURNACE_BIN',
                                    _candidatos_furnace())
    if not furnace_bin:
        raise RuntimeError(
            'Furnace não encontrado: exports de áudio/VGM pulados '
            '(o .fur e a auditoria foram gerados). Instale o Furnace '
            'Tracker ou aponte o caminho com --furnace <caminho> '
            '(ou a variável FURNACE_BIN).')
    saidas = {}
    avisos = []
    wav = base + '.wav'
    _rodar([furnace_bin, '-console', '-loglevel', 'error',
            '-loops', '0', '-output', wav, fur_path])
    saidas['wav'] = wav
    vgm = base + '.vgm'
    _rodar([furnace_bin, '-console', '-loglevel', 'error',
            '-loops', '0', '-vgmout', vgm, '-direct', fur_path])
    saidas['vgm'] = vgm
    vgz = base + '.vgz'
    with open(vgm, 'rb') as f_in, gzip.open(vgz, 'wb') as f_out:
        shutil.copyfileobj(f_in, f_out)
    saidas['vgz'] = vgz
    ffmpeg_bin = _achar_ferramenta('ffmpeg', ffmpeg, 'FFMPEG_BIN')
    if not ffmpeg_bin:
        avisos.append('ffmpeg não encontrado: .mp3/.flac pulados '
                      '(use --ffmpeg <caminho>).')
        return saidas, avisos
    mp3 = base + '.mp3'
    _rodar([ffmpeg_bin, '-y', '-loglevel', 'error', '-i', wav,
            '-codec:a', 'libmp3lame', '-b:a', '192k', mp3])
    saidas['mp3'] = mp3
    flac = base + '.flac'
    _rodar([ffmpeg_bin, '-y', '-loglevel', 'error', '-i', wav,
            '-codec:a', 'flac', flac])
    saidas['flac'] = flac
    amostra = base + '-amostra%d.mp3' % amostra_seg
    _rodar([ffmpeg_bin, '-y', '-loglevel', 'error', '-i', wav,
            '-t', str(amostra_seg),
            '-codec:a', 'libmp3lame', '-b:a', '192k', amostra])
    saidas['amostra_mp3'] = amostra
    return saidas, avisos


def analisar_wav(path):
    with wave.open(path, 'rb') as w:
        n = w.getnframes()
        sr = w.getframerate()
        canais = w.getnchannels()
        largura = w.getsampwidth()
        raw = w.readframes(n)
    if largura == 2:
        amostras = array.array('h')
        amostras.frombytes(raw)
        escala = 32768.0
    elif largura == 4:
        amostras = array.array('i')
        amostras.frombytes(raw)
        escala = 2147483648.0
    else:
        raise ValueError('wav com largura inesperada: %d' % largura)
    pico = max((abs(a) for a in amostras), default=0) / escala
    rms = math.sqrt(sum((a / escala) ** 2 for a in amostras)
                    / max(1, len(amostras)))
    db = lambda x: round(20 * math.log10(x), 2) if x > 0 else None
    return dict(duracao_seg=round(n / sr, 2), sample_rate=sr,
                canais=canais, pico_dbfs=db(pico), rms_dbfs=db(rms))


# ---------------------------------------------------------------------
# 7. Exportador SMPS (variante Sonic 1, driver 68k)
# ---------------------------------------------------------------------
# Formato conforme a documentação pública da cena (SMPS2ASM do
# Flamewing, _smps2asm_inc.asm; SCHG Music Hacking):
# - header: dc.w ponteiro das vozes (relativo ao início da música),
#   dc.b canais FM (inclui o DAC: 6), dc.b canais PSG (3),
#   dc.b tempo divider, dc.b tempo principal ("modifier"),
#   header DAC (dc.w ptr, dc.b pitch, dc.b volume),
#   headers FM (dc.w ptr, dc.b transposição, dc.b volume),
#   headers PSG (dc.w ptr, dc.b transposição, dc.b volume,
#   dc.b envelope de frequência=0, dc.b envelope de volume).
# - stream: $80 = pausa, $81-$DF = nota (nC0=$81, nC4 = MIDI 60),
#   $01-$7F = duração (acumula na nota/pausa atual, multiplicada
#   pelo divider), $E0-$FF = flags de coordenação:
#   E0 pan/AMS/FMS, E6 altera volume FM, E7 sem ataque, EF voz FM,
#   F0/F1 modulação, F2 fim do canal, F3 forma do noise PSG,
#   F5 voz PSG, F6 jump (loop), EC altera volume PSG.
# - DAC Sonic 1: $81 kick, $82 snare, $83 timpani, $88-$8B timpani
#   em alturas variantes (hi/mid/low/vlow).
# - voz FM: 25 bytes (feedback/algoritmo + 6 grupos de 4 operadores
#   na ordem op4,op3,op2,op1 do driver S1, TL com bit de carrier).
# - tempo S1: frames por unidade = divider * main/(main-1) a 60 Hz;
#   escolhemos unidades/semicolcheia + divider + main p/ casar o BPM.

SMPS_DAC_IDS = {'kick': 0x81, 'snare': 0x82, 'clap': 0x82}
SMPS_FLAG_PARAMS = {0xE0: 1, 0xE1: 1, 0xE2: 1, 0xE3: 0, 0xE4: 0,
                    0xE5: 1, 0xE6: 1, 0xE7: 0, 0xE8: 1, 0xE9: 1,
                    0xEA: 1, 0xEB: 1, 0xEC: 1, 0xED: 0, 0xEE: 0,
                    0xEF: 1, 0xF0: 4, 0xF1: 0, 0xF2: 0, 0xF3: 1,
                    0xF4: 0, 0xF5: 1, 0xF6: 2, 0xF7: 4, 0xF8: 2,
                    0xF9: 0}
_NOTAS_ASM = ['C', 'Cs', 'D', 'Eb', 'E', 'F', 'Fs', 'G', 'Ab', 'A',
              'Bb', 'B']


def _smps_tempo(bpm):
    """Escolhe (unidades/semicolcheia, divider, main) p/ o BPM."""
    alvo = 900.0 / bpm          # frames por semicolcheia a 60 Hz
    melhor = None
    for unidades in range(1, 13):
        for divider in (1, 2, 3):
            for main in range(2, 256):
                frames = unidades * divider * main / (main - 1)
                erro = abs(frames - alvo) / alvo
                # desempate: divider 1 e unidades "musicais" primeiro
                custo = erro + (0.002 if divider > 1 else 0) \
                    + (0.001 if unidades not in (3, 4, 5, 6, 8, 12)
                       else 0)
                if melhor is None or custo < melhor[0]:
                    melhor = (custo, unidades, divider, main, frames)
    _, unidades, divider, main, frames = melhor
    return dict(unidades_por_semicolcheia=unidades, divider=divider,
                tempo_principal=main,
                bpm_resultante=round(900.0 / frames, 2),
                erro_pct=round(100.0 * (900.0 / frames - bpm) / bpm, 2))


def _smps_voice_bytes(familia):
    """Patch FM -> 25 bytes de voz SMPS (ordem S1: op4,op3,op2,op1)."""
    alg, fb, ops = PATCHES[familia]
    ordem = [3, 2, 1, 0]
    # bits de carrier no TL, como as macros SMPS2ASM (SourceSMPS2ASM=0)
    mascara = {0: 0x80,
               1: 0x80 if alg >= 5 else 0,
               2: 0x80 if alg >= 4 else 0,
               3: 0x80 if alg == 7 else 0}
    dados = bytearray([(fb << 3) | alg])
    dados += bytes((ops[i][0] << 4) | ops[i][1] for i in ordem)  # DT/MULT
    dados += bytes(((ops[i][8] if len(ops[i]) > 8 else 0) << 6)
                   | ops[i][3] for i in ordem)                   # RS/AR
    dados += bytes(((ops[i][10] if len(ops[i]) > 10 else 0) << 7)
                   | ops[i][4] for i in ordem)                   # AM/DR
    dados += bytes(ops[i][5] for i in ordem)                      # D2R
    dados += bytes((ops[i][6] << 4) | ops[i][7] for i in ordem)  # SL/RR
    dados += bytes((ops[i][2] & 0x7F) | mascara[i] for i in ordem)  # TL
    assert len(dados) == 25
    return bytes(dados)


def _smps_nome_nota(pitch):
    return 'n%s%d' % (_NOTAS_ASM[pitch % 12], pitch // 12 - 1)


def _smps_familia(nota):
    familia = familia_do_programa(nota['program'])
    if nota['funcao'] == 'melodia' and familia == 'dist':
        familia = 'lead'
    return _familia_efetiva(nota['funcao'], familia)


def _smps_nivel(nota):
    return (nota['velocity'] / 127.0) ** 0.7 \
        * (nota['cc7'] / 127.0) * (nota['cc11'] / 127.0) \
        * GANHO_FUNCAO[nota['funcao']]


def _smps_tokens_melodicos(notas, total_steps, unidades, tipo_canal,
                           vol_base, vozes, midi):
    """Tokens de um canal FM/PSG a partir das notas alocadas."""
    tokens = []
    notas = sorted(notas, key=lambda n: n['start_step'])
    if tipo_canal == 'fm':
        pans = sorted(n['pan'] for n in notas) or [64]
        pan = pans[len(pans) // 2]
        direcao = 'panLeft' if pan < 40 else \
            'panRight' if pan > 88 else 'panCentre'
        tokens.append(('pan', direcao))
        # modulação básica se a fonte da melodia usa CC1
        if notas and notas[0]['funcao'] == 'melodia' and \
                midi['mod_count'].get(notas[0]['channel']):
            tokens.append(('modset', (0x0A, 0x01, 0x01, 0x04)))
            tokens.append(('modon', None))
    else:
        tokens.append(('psgvoice', 0))
    cursor = 0
    voz_atual = None
    atenuacao = vol_base
    for i, n in enumerate(notas):
        if n['start_step'] < cursor:
            continue  # canal monofônico: onset sobreposto perde
        if n['start_step'] > cursor:
            tokens.append(('rest', (n['start_step'] - cursor)
                           * unidades))
            cursor = n['start_step']
        if tipo_canal == 'fm':
            familia = _smps_familia(n)
            if familia not in vozes:
                vozes.append(familia)
            if vozes.index(familia) != voz_atual:
                voz_atual = vozes.index(familia)
                tokens.append(('voice', voz_atual))
            alvo_at = vol_base + round((1 - _smps_nivel(n)) * 24)
        else:
            alvo_at = vol_base + round((1 - _smps_nivel(n)) * 6)
        delta = alvo_at - atenuacao
        if abs(delta) >= 3:
            tokens.append(('vol_fm' if tipo_canal == 'fm'
                           else 'vol_psg', delta))
            atenuacao = alvo_at
        pitch = n['pitch_out']
        if tipo_canal == 'fm':
            pitch = max(12, min(106, pitch))
        else:
            while pitch < 45:
                pitch += 12
            while pitch > 81:      # nMaxPSG = nA5 no S1/S2
                pitch -= 12
        # corta no próximo onset do canal (e no fim): sem isso,
        # nota que soa além da seguinte estica o canal inteiro
        proximo = (notas[i + 1]['start_step']
                   if i + 1 < len(notas) else total_steps)
        fim = min(n['end_step'], proximo, total_steps)
        dur_steps = max(1, fim - n['start_step'])
        tokens.append(('note', pitch, dur_steps * unidades))
        cursor = n['start_step'] + dur_steps
    if cursor < total_steps:
        tokens.append(('rest', (total_steps - cursor) * unidades))
    return tokens


def _smps_tokens_bateria(hits, total_steps, unidades, alvo):
    """Tokens do DAC (alvo 5) ou do noise PSG3 (alvo 8)."""
    tokens = []
    if alvo == 8:
        tokens.append(('noiseform', 0xE6))   # white noise, taxa média
    meus = sorted([h for h in hits if h[0] == alvo],
                  key=lambda h: h[1])
    cursor = 0
    dur_tipo = {'hat_fechado': 1, 'ride': 1, 'hat_aberto': 2,
                'crash': 4, 'clap': 2, 'perc': 1, 'perc_noise': 1}
    for i, (_, passo, n, tipo) in enumerate(meus):
        if passo > cursor:
            tokens.append(('rest', (passo - cursor) * unidades))
            cursor = passo
        proximo = meus[i + 1][1] if i + 1 < len(meus) else total_steps
        if alvo == 5:
            if tipo == 'tom':
                dac = 0x88 if n['pitch'] >= 48 else \
                    0x89 if n['pitch'] >= 45 else \
                    0x8A if n['pitch'] >= 43 else 0x8B
            else:
                dac = SMPS_DAC_IDS[tipo]
            dur_steps = max(1, proximo - passo)
            tokens.append(('dac', dac, dur_steps * unidades))
            cursor = passo + dur_steps
        else:
            dur_steps = max(1, min(dur_tipo.get(tipo, 1),
                                   proximo - passo))
            tokens.append(('note', 81, dur_steps * unidades))
            cursor = passo + dur_steps
    if cursor < total_steps:
        tokens.append(('rest', (total_steps - cursor) * unidades))
    return tokens


def _smps_dur_chunks(dur, divider):
    """Durações SMPS acumulam; pedaços <= $7F (e dur*divider < 256)."""
    teto = min(0x7F, 255 // divider)
    chunks = []
    while dur > teto:
        chunks.append(teto)
        dur -= teto
    chunks.append(max(1, dur))
    return chunks


def _smps_encode(tokens, divider, loop, offset_canal):
    """Tokens -> bytes do stream. Devolve (bytes, notas, dur_unidades)."""
    dados = bytearray()
    notas = 0
    dur_total = 0
    jump_pos = None
    for tok in tokens:
        tipo = tok[0]
        if tipo == 'pan':
            dados += bytes([0xE0, {'panLeft': 0x80, 'panRight': 0x40,
                                   'panCentre': 0xC0}[tok[1]]])
        elif tipo == 'modset':
            dados.append(0xF0)
            dados += bytes(tok[1])
        elif tipo == 'modon':
            dados.append(0xF1)
        elif tipo == 'psgvoice':
            dados += bytes([0xF5, tok[1]])
        elif tipo == 'noiseform':
            dados += bytes([0xF3, tok[1]])
        elif tipo == 'voice':
            dados += bytes([0xEF, tok[1]])
        elif tipo == 'vol_fm':
            dados += bytes([0xE6, tok[1] & 0xFF])
        elif tipo == 'vol_psg':
            dados += bytes([0xEC, tok[1] & 0xFF])
        elif tipo in ('note', 'dac', 'rest'):
            if tipo == 'note':
                dados.append(tok[1] + 0x75)   # nC4 ($B1) = MIDI 60
                dur = tok[2]
                notas += 1
            elif tipo == 'dac':
                dados.append(tok[1])
                dur = tok[2]
                notas += 1
            else:
                dados.append(0x80)
                dur = tok[1]
            dados += bytes(_smps_dur_chunks(dur, divider))
            dur_total += dur
        elif tipo == 'end':
            if loop:
                dados.append(0xF6)
                jump_pos = len(dados)      # posição da palavra
                dados += b'\0\0'
            else:
                dados.append(0xF2)
    if jump_pos is not None:
        # macro smpsJump (S1): dc.w loc-*-1, * = posição da palavra
        valor = offset_canal - (offset_canal + jump_pos) - 1
        struct.pack_into('>h', dados, jump_pos, valor)
    return bytes(dados), notas, dur_total


def _smps_asm_canal(tokens, divider, loop, label):
    linhas = []
    dc = []

    def flush():
        if dc:
            linhas.append('\tdc.b\t' + ', '.join(dc))
            dc.clear()

    for tok in tokens:
        tipo = tok[0]
        if tipo == 'pan':
            flush()
            linhas.append('\tsmpsPan\t%s, $00' % tok[1])
        elif tipo == 'modset':
            flush()
            linhas.append('\tsmpsModSet\t$%02X, $%02X, $%02X, $%02X'
                          % tok[1])
        elif tipo == 'modon':
            flush()
            linhas.append('\tsmpsModOn')
        elif tipo == 'psgvoice':
            flush()
            linhas.append('\tsmpsPSGvoice\t$%02X' % tok[1])
        elif tipo == 'noiseform':
            flush()
            linhas.append('\tsmpsPSGform\t$%02X' % tok[1])
        elif tipo == 'voice':
            flush()
            linhas.append('\tsmpsSetvoice\t$%02X' % tok[1])
        elif tipo == 'vol_fm':
            flush()
            linhas.append('\tsmpsFMAlterVol\t$%02X' % (tok[1] & 0xFF))
        elif tipo == 'vol_psg':
            flush()
            linhas.append('\tsmpsPSGAlterVol\t$%02X' % (tok[1] & 0xFF))
        elif tipo in ('note', 'dac', 'rest'):
            if tipo == 'note':
                nome, dur = _smps_nome_nota(tok[1]), tok[2]
            elif tipo == 'dac':
                nome = {0x81: 'dKick', 0x82: 'dSnare', 0x83: 'dTimpani',
                        0x88: 'dHiTimpani', 0x89: 'dMidTimpani',
                        0x8A: 'dLowTimpani',
                        0x8B: 'dVLowTimpani'}[tok[1]]
                dur = tok[2]
            else:
                nome, dur = 'nRst', tok[1]
            dc.append(nome)
            dc += ['$%02X' % c
                   for c in _smps_dur_chunks(dur, divider)]
            if len(dc) >= 8:
                flush()
        elif tipo == 'end':
            flush()
            linhas.append('\tsmpsJump\t%s' % label if loop
                          else '\tsmpsStop')
    flush()
    return linhas


def _smps_prefixo(stem):
    partes = re.split(r'[^0-9A-Za-z]+', stem)
    prefixo = ''.join(p[:1].upper() + p[1:] for p in partes if p)
    if not prefixo or prefixo[0].isdigit():
        prefixo = 'Mus' + prefixo
    return prefixo


def build_smps(titulo, stem, bpm, total_steps, colocadas, hits,
               midi, loop=False):
    """Gera (.bin, .asm, info) SMPS Sonic 1 a partir do arranjo."""
    tempo = _smps_tempo(bpm)
    unidades = tempo['unidades_por_semicolcheia']
    divider = tempo['divider']
    prefixo = _smps_prefixo(stem)
    vol_fm_base = [0x0C, 0x14, 0x18, 0x18, 0x10]
    vol_psg_base = [0x04, 0x06, 0x02]
    vozes = []
    canais = []      # (label, tokens, vol_header, tipo)
    canais.append((prefixo + '_DAC',
                   _smps_tokens_bateria(hits, total_steps, unidades, 5),
                   0, 'dac'))
    for c in range(5):
        canais.append(('%s_FM%d' % (prefixo, c + 1),
                       _smps_tokens_melodicos(
                           [n for n in colocadas if n['alvo'] == c],
                           total_steps, unidades, 'fm',
                           vol_fm_base[c], vozes, midi),
                       vol_fm_base[c], 'fm'))
    for i, c in enumerate((6, 7)):
        canais.append(('%s_PSG%d' % (prefixo, i + 1),
                       _smps_tokens_melodicos(
                           [n for n in colocadas if n['alvo'] == c],
                           total_steps, unidades, 'psg',
                           vol_psg_base[i], vozes, midi),
                       vol_psg_base[i], 'psg'))
    canais.append((prefixo + '_PSG3',
                   _smps_tokens_bateria(hits, total_steps, unidades, 8),
                   vol_psg_base[2], 'psg'))
    for _, tokens, _, _ in canais:
        tokens.append(('end', None))
    if not vozes:
        vozes = ['lead']

    # ---- binário ----
    header_len = 2 + 2 + 2 + 4 + 5 * 4 + 3 * 6
    streams = []
    offset = header_len
    for label, tokens, _, _ in canais:
        dados, notas, dur = _smps_encode(tokens, divider, loop, offset)
        streams.append((label, dados, notas, dur))
        offset += len(dados)
    vozes_offset = offset
    binario = bytearray()
    binario += struct.pack('>H', vozes_offset)
    binario += bytes([6, 3, divider, tempo['tempo_principal']])
    pos = header_len
    for i, (label, dados, _, _) in enumerate(streams):
        binario += struct.pack('>H', pos)
        if i == 0:                       # DAC: pitch, volume
            binario += bytes([0, 0])
        elif i <= 5:                     # FM: transposição, volume
            binario += bytes([0, canais[i][2]])
        else:                            # PSG: transp, vol, mod, voz
            binario += bytes([0, canais[i][2], 0, 0])
        pos += len(dados)
    assert len(binario) == header_len
    for _, dados, _, _ in streams:
        binario += dados
    for familia in vozes:
        binario += _smps_voice_bytes(familia)

    # ---- asm SMPS2ASM ----
    asm = []
    asm.append('; %s' % titulo)
    asm.append('; Gerado pelo MID2MD a partir de MIDI (arranjo '
               'automático). Autor: %s.' % AUTOR)
    asm.append('; Formato SMPS2ASM (driver Sonic 1): requer o '
               '_smps2asm_inc.asm da disassembly com '
               'SonicDriverVer = 1.')
    asm.append('; Para Sonic 2/3K/Flamedriver, monte com o '
               'SonicDriverVer correspondente: as macros convertem '
               'tempo, ponteiros e ordem dos operadores.')
    asm.append('; DAC Sonic 1: dKick/dSnare/dTimpani ($81-$83), '
               'timpani variantes $88-$8B. PSG3 = noise (hi-hat).')
    asm.append('')
    asm.append('%s_Header:' % prefixo)
    asm.append('\tsmpsHeaderStartSong 1')
    asm.append('\tsmpsHeaderVoice\t%s_Voices' % prefixo)
    asm.append('\tsmpsHeaderChan\t$06, $03')
    asm.append('\tsmpsHeaderTempo\t$%02X, $%02X'
               % (divider, tempo['tempo_principal']))
    asm.append('\tsmpsHeaderDAC\t%s_DAC' % prefixo)
    for c in range(5):
        asm.append('\tsmpsHeaderFM\t%s_FM%d, smpsPitch00, $%02X'
                   % (prefixo, c + 1, vol_fm_base[c]))
    for i in range(3):
        asm.append('\tsmpsHeaderPSG\t%s_PSG%d, smpsPitch00, $%02X, '
                   '$00, $00' % (prefixo, i + 1, vol_psg_base[i]))
    for label, tokens, _, _ in canais:
        asm.append('')
        asm.append('%s:' % label)
        asm += _smps_asm_canal(tokens, divider, loop, label)
    asm.append('')
    asm.append('%s_Voices:' % prefixo)
    for idx, familia in enumerate(vozes):
        alg, fb, ops = PATCHES[familia]
        asm.append('; Voz $%02X: %s' % (idx, familia))
        asm.append('\tsmpsVcAlgorithm\t$%02X' % alg)
        asm.append('\tsmpsVcFeedback\t$%02X' % fb)
        asm.append('\tsmpsVcUnusedBits\t$00')
        for macro, campo in (('smpsVcDetune', 0),
                             ('smpsVcCoarseFreq', 1),
                             ('smpsVcAttackRate', 3),
                             ('smpsVcDecayRate1', 4),
                             ('smpsVcDecayRate2', 5),
                             ('smpsVcDecayLevel', 6),
                             ('smpsVcReleaseRate', 7),
                             ('smpsVcTotalLevel', 2)):
            asm.append('\t%s\t%s' % (macro, ', '.join(
                '$%02X' % ops[i][campo] for i in range(4))))
    info = dict(
        tempo=tempo, loop=loop, prefixo=prefixo,
        vozes=vozes,
        canais=[dict(label=label, bytes=len(dados), notas=notas,
                     duracao_unidades=dur)
                for label, dados, notas, dur in streams],
        bytes_total=len(binario),
        dac_ids_usados=sorted({tok[1] for _, tokens, _, _ in canais
                               for tok in tokens if tok[0] == 'dac'}))
    return bytes(binario), '\n'.join(asm) + '\n', info


def validar_smps_bin(dados):
    """Relê o .bin SMPS e confere estrutura, notas e durações."""
    if len(dados) < 6:
        raise ValueError('SMPS curto demais')
    vozes_ptr = struct.unpack('>H', dados[0:2])[0]
    fm_count, psg_count = dados[2], dados[3]
    divider, main = dados[4], dados[5]
    pos = 6
    ponteiros = []
    for _ in range(fm_count):
        ponteiros.append(struct.unpack('>H', dados[pos:pos + 2])[0])
        pos += 4
    for _ in range(psg_count):
        ponteiros.append(struct.unpack('>H', dados[pos:pos + 2])[0])
        pos += 6
    if not (0 < vozes_ptr < len(dados)):
        raise ValueError('ponteiro de vozes fora do arquivo')
    if (len(dados) - vozes_ptr) % 25 != 0:
        raise ValueError('banco de vozes não é múltiplo de 25 bytes')
    canais = []
    for ptr in ponteiros:
        if not (0 < ptr < len(dados)):
            raise ValueError('ponteiro de canal fora do arquivo')
        i = ptr
        notas = dur = 0
        fim = None
        while i < len(dados):
            b = dados[i]
            i += 1
            if b == 0:
                raise ValueError('byte $00 no stream (canal %d)' % ptr)
            if b < 0x80:
                dur += b
            elif b == 0x80:
                pass
            elif b < 0xE0:
                notas += 1
            elif b in SMPS_FLAG_PARAMS:
                npar = SMPS_FLAG_PARAMS[b]
                if b == 0xF6:
                    alvo = struct.unpack('>h', dados[i:i + 2])[0]
                    fim = ('jump', i + 1 + alvo)
                elif b == 0xF2:
                    fim = ('stop', None)
                i += npar
                if fim:
                    break
            else:
                raise ValueError('flag desconhecida $%02X' % b)
        if fim is None:
            raise ValueError('canal sem F2/F6 (ptr %d)' % ptr)
        canais.append(dict(ponteiro=ptr, notas=notas,
                           duracao_unidades=dur, fim=fim[0],
                           destino_jump=fim[1]))
    return dict(vozes_ptr=vozes_ptr, fm_count=fm_count,
                psg_count=psg_count, divider=divider,
                tempo_principal=main,
                vozes=(len(dados) - vozes_ptr) // 25,
                canais=canais, bytes_total=len(dados))



def _tradução_instrumentos(infos, colocadas, perfil='dualpcm'):
    """Tabela instrumento a instrumento: programa GM -> família ->
    patch -> canal de destino, com notas de entrada/mantidas.
    Nenhum instrumento some sem registro."""
    prof = PERFIS[perfil]
    mantidas = Counter()
    destinos = defaultdict(Counter)
    for c in colocadas:
        chave = (c['channel'], c['program'])
        mantidas[chave] += 1
        destinos[chave][prof['nomes'][c['alvo']]] += 1
    tabela = []
    for ch in sorted(infos):
        info = infos[ch]
        if info['bateria']:
            tabela.append(dict(
                canal_midi=ch + 1, nome_canal=info['nome'],
                programa_gm=None, instrumento='Bateria/percussão GM',
                familia='bateria',
                patch=('PCM1 kick + PCM2 snare/tom/crash + noise '
                       'hat/ride + PSG perc (ver bateria_tradução)'
                       if perfil == 'dualpcm' else
                       'PCM mono kick/snare/tom/crash por '
                       'prioridade + noise hat/ride + PSG perc '
                       '(ver bateria_tradução)'),
                funcao='bateria', notas_entrada=info['notas'],
                notas_mantidas=None,
                canais_destino=(['PCM1 kick', 'PCM2 snare/tom',
                                 'Noise hi-hat']
                                if perfil == 'dualpcm' else
                                ['PCM mono bateria',
                                 'Noise hi-hat'])))
            continue
        for prog in info['programas']:
            familia = familia_do_programa(prog)
            if info['funcao'] == 'melodia' and familia == 'dist':
                familia = 'lead'
            chave = (ch, prog)
            tabela.append(dict(
                canal_midi=ch + 1, nome_canal=info['nome'],
                programa_gm=prog,
                instrumento=NOMES_GM[prog] if 0 <= prog < 128
                else 'programa %d' % prog,
                familia=familia, patch='FM ' + familia,
                funcao=info['funcao'],
                notas_entrada=info['notas'],
                notas_mantidas=mantidas.get(chave, 0),
                canais_destino=[d for d, _ in
                                destinos[chave].most_common()]))
    return tabela


def _arranjar_smps(entrada, dir_saida, titulo, midi, infos, quant,
                   colocadas, hits, stats, triade, loop,
                   fazer_exports=True, amostra_seg=60, furnace=None,
                   ffmpeg=None, guia_resumo=None, origem=None,
                   nome_base=None, fontes_resumo=None, estrito_resumo=None,
                   extras_auditoria=None, total_steps_override=None,
                   ajustes_preview=None, auditoria_patches=None):
    stem = nome_base or os.path.splitext(
        os.path.basename(entrada))[0]
    if not titulo:
        titulo = '%s (arranjo SMPS MID2MD)' % stem.capitalize()
    max_step = total_steps_override or max(
        [n['end_step'] for n in midi['notes']] or [64])
    binario, asm, info = build_smps(titulo, stem, midi['bpm'],
                                    max_step, colocadas, hits, midi,
                                    loop=loop)
    base = os.path.join(dir_saida, stem + '-smps')
    bin_path = base + '.bin'
    asm_path = base + '.asm'
    open(bin_path, 'wb').write(binario)
    with open(asm_path, 'w', encoding='utf-8') as f:
        f.write(asm)
    validacao = validar_smps_bin(binario)
    esperado_notas = [c['notas'] for c in info['canais']]
    lido_notas = [c['notas'] for c in validacao['canais']]
    esperado_dur = max_step * info['tempo']['unidades_por_semicolcheia']
    validacao['notas_conferem'] = esperado_notas == lido_notas
    validacao['duracoes_conferem'] = all(
        c['duracao_unidades'] == esperado_dur
        for c in validacao['canais'])
    if not (validacao['notas_conferem']
            and validacao['duracoes_conferem']):
        raise RuntimeError('validação SMPS falhou: %s' % validacao)
    auditoria = dict(
        ferramenta='MID2MD', driver='smps (Sonic 1)',
        entrada=os.path.basename(entrada), titulo=titulo,
        autor=AUTOR,
        midi=dict(formato=midi['format'], ppq=midi['ppq'],
                  notas_total=len(midi['notes']),
                  bpm_usado=round(midi['bpm'], 2),
                  compasso='%d/%d' % midi['time_sig'],
                  duracao_seg=round(midi['duration_sec'], 2),
                  pitch_bend_eventos=sum(
                      midi['pitch_bend_count'].values()),
                  modulacao_eventos=sum(midi['mod_count'].values()),
                  notas_seguradas_por_sustain=midi['sustain_held']),
        canais=[infos[ch] for ch in sorted(infos)],
        quantizacao=quant, alocacao=stats, triade=triade,
        total_linhas=max_step, smps=info, validacao_bin=validacao,
        arquivos=dict(bin=os.path.basename(bin_path),
                      asm=os.path.basename(asm_path)),
        limites=[
            'SMPS Sonic 1 tem 1 DAC: kick/snare/tom simultâneos '
            'concorrem e o de menor prioridade é descartado '
            '(contabilizado na auditoria)',
            'samples DAC são os do Sonic 1 ($81 kick, $82 snare, '
            '$83/$88-$8B timpani); hi-hat vai no noise do PSG3',
            'pan aplicado de forma dura (L/centro/R) por canal FM '
            'a partir do pan MIDI mediano da fonte',
            'pitch bend contado e reportado, não aplicado',
            'mudança de tempo: usa o tempo dominante',
            'validado estruturalmente (parser próprio); ainda não '
            'testado montado numa ROM/emulador',
        ])
    if auditoria_patches:
        auditoria['patches_personalizados'] = auditoria_patches
    if guia_resumo:
        auditoria['guia_mp3'] = guia_resumo
    if fontes_resumo:
        auditoria['fontes'] = fontes_resumo
    if estrito_resumo:
        auditoria['estrito_mp3'] = estrito_resumo
    if extras_auditoria:
        auditoria.update(extras_auditoria)
    if origem:
        auditoria['origem'] = origem
    if fazer_exports:
        # Render de preview do arranjo SMPS via Furnace (mapeia os
        # canais SMPS p/ o preset DualPCM só p/ ouvir: FM1-5 iguais,
        # DAC vira PCM1/2, PSG1/2 e noise nas casas do PSG).
        try:
            mapa = {0: 0, 1: 1, 2: 2, 3: 3, 4: 4, 6: 7, 7: 8}
            col_prev = [dict(c, alvo=mapa[c['alvo']])
                        for c in colocadas if c['alvo'] in mapa]
            hits_prev = []
            for alvo, passo, n, tipo in hits:
                alvo_prev = (5 if tipo == 'kick'
                             else 6 if tipo in ('snare', 'tom',
                                                'clap', 'crash')
                             else 9 if tipo == 'perc'
                             else 10)
                hits_prev.append((alvo_prev, passo, n, tipo))
            total_prev = int(math.ceil(max_step / 64.0)) * 64
            linhas, instrumentos, sample_blocks, mix_info = montar_linhas(
                col_prev, hits_prev, total_prev,
                ajustes=ajustes_preview)
            fur_prev = build_fur(
                titulo + ' (preview)', midi['bpm'], total_prev,
                linhas, instrumentos, sample_blocks,
                'Preview audivel do arranjo SMPS gerado pelo MID2MD '
                '(render Furnace DualPCM; o arquivo de jogo e o '
                '.bin/.asm SMPS). Autor: %s.' % AUTOR)
            fur_path = os.path.join(dir_saida,
                                    stem + '-smps-preview.fur')
            open(fur_path, 'wb').write(fur_prev)
            saidas, avisos = exportar(fur_path, base, amostra_seg,
                                      furnace=furnace, ffmpeg=ffmpeg)
            auditoria['exports'] = {
                k: dict(arquivo=os.path.basename(v),
                        bytes=os.path.getsize(v))
                for k, v in saidas.items()}
            auditoria['exports_preview_fur'] = os.path.basename(
                fur_path)
            if avisos:
                auditoria['exports_avisos'] = avisos
            auditoria['wav'] = analisar_wav(saidas['wav'])
        except RuntimeError as e:
            auditoria['exports_erro'] = str(e)
            print('Aviso: %s' % e, file=sys.stderr)
    audit_path = os.path.join(dir_saida, 'auditoria-smps.json')
    with open(audit_path, 'w', encoding='utf-8') as f:
        json.dump(auditoria, f, ensure_ascii=False, indent=1)
    return auditoria, bin_path, audit_path


# ---------------------------------------------------------------------
# 8. MP3: guia de dinâmica (MIDI + MP3) e transcrição (MP3 sem MIDI)
# ---------------------------------------------------------------------
# Guia: análise só com biblioteca padrão (FFT própria). O guia v1
# mede duração, loudness por compasso/seção e brilho espectral; com
# --mp3-mix aplica a dinâmica do guia aos volumes por compasso, de
# forma suave e limitada. Timbre por instrumento a partir do guia
# exige separar stems e é fase seguinte — não é prometido aqui.
# Sem MIDI: transcrição com o Basic Pitch (Spotify), se instalado;
# sem ele, erro claro com o comando de instalação, sem arquivo falso.

EXT_AUDIO = ('.mp3', '.wav', '.ogg', '.flac', '.m4a')
EXT_MIDI = ('.mid', '.midi')
EXT_MOD = ('.mod',)


class ErroUso(RuntimeError):
    """Erro de uso/ambiente com mensagem pronta p/ o usuário."""


def _db(x):
    return round(20 * math.log10(x), 2) if x > 0 else None


def _fft_magnitudes(amostras):
    """FFT radix-2 iterativa (stdlib); devolve magnitudes 0..N/2."""
    n = 1
    while n < len(amostras):
        n *= 2
    a = [complex(amostras[i], 0.0) if i < len(amostras) else 0j
         for i in range(n)]
    j = 0
    for i in range(1, n):
        bit = n >> 1
        while j & bit:
            j ^= bit
            bit >>= 1
        j |= bit
        if i < j:
            a[i], a[j] = a[j], a[i]
    tam = 2
    while tam <= n:
        ang = -2 * math.pi / tam
        wlen = complex(math.cos(ang), math.sin(ang))
        for i in range(0, n, tam):
            w = 1 + 0j
            for k in range(tam // 2):
                u = a[i + k]
                v = a[i + k + tam // 2] * w
                a[i + k] = u + v
                a[i + k + tam // 2] = u - v
                w *= wlen
        tam *= 2
    return [abs(x) for x in a[:n // 2 + 1]]


def _ler_wav_mono(path):
    """Lê .wav (8/16/24/32 bits, qualquer nº de canais) -> mono float."""
    with wave.open(path, 'rb') as w:
        n, sr = w.getnframes(), w.getframerate()
        canais, largura = w.getnchannels(), w.getsampwidth()
        raw = w.readframes(n)
    amostras = []
    if largura == 1:
        vals = [(b - 128) / 128.0 for b in raw]
    elif largura == 2:
        arr = array.array('h')
        arr.frombytes(raw[:len(raw) // 2 * 2])
        vals = [v / 32768.0 for v in arr]
    elif largura == 3:
        vals = []
        for i in range(0, len(raw) - 2, 3):
            v = raw[i] | (raw[i + 1] << 8) | (raw[i + 2] << 16)
            if v >= 0x800000:
                v -= 0x1000000
            vals.append(v / 8388608.0)
    elif largura == 4:
        arr = array.array('i')
        arr.frombytes(raw[:len(raw) // 4 * 4])
        vals = [v / 2147483648.0 for v in arr]
    else:
        raise ErroUso('wav com largura inesperada: %d bytes' % largura)
    if canais > 1:
        amostras = [sum(vals[i:i + canais]) / canais
                    for i in range(0, len(vals) - canais + 1, canais)]
    else:
        amostras = vals
    return amostras, sr


def _decodificar_guia(path, ffmpeg=None):
    """Guia -> (amostras mono float, sample_rate, método).

    .wav é lido direto (stdlib); os demais formatos passam pelo
    ffmpeg p/ PCM mono 22050 Hz em arquivo temporário."""
    if path.lower().endswith('.wav'):
        try:
            amostras, sr = _ler_wav_mono(path)
            return amostras, sr, 'wav lido direto (stdlib)'
        except (wave.Error, EOFError):
            pass  # wav exótico: tenta o ffmpeg abaixo
    ffmpeg_bin = _achar_ferramenta('ffmpeg', ffmpeg, 'FFMPEG_BIN')
    if not ffmpeg_bin:
        raise ErroUso(
            'para usar MP3/áudio como guia é preciso o ffmpeg '
            '(decodificar o guia). Instale o ffmpeg ou aponte o '
            'caminho com --ffmpeg <caminho> (ou $FFMPEG_BIN). '
            'Guia em .wav comum dispensa o ffmpeg.')
    import tempfile
    fd, tmp = tempfile.mkstemp(suffix='.wav', prefix='mid2md-guia-')
    os.close(fd)
    try:
        _rodar([ffmpeg_bin, '-y', '-loglevel', 'error', '-i', path,
                '-ac', '1', '-ar', '22050', '-codec:a', 'pcm_s16le',
                tmp])
        amostras, sr = _ler_wav_mono(tmp)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return amostras, sr, 'ffmpeg -> PCM mono 22050 Hz'


def analisar_guia(path, midi, ffmpeg=None):
    """Analisa o áudio-guia alinhado ao BPM/compasso do MIDI."""
    amostras, sr, metodo = _decodificar_guia(path, ffmpeg)
    if not amostras:
        raise ErroUso('guia de áudio vazio ou ilegível: %s' % path)
    dur_guia = len(amostras) / sr
    dur_midi = midi['duration_sec']
    diferenca = dur_guia - dur_midi
    aviso = abs(diferenca) > 2.0 or (
        dur_midi > 0 and abs(diferenca) / dur_midi > 0.03)
    pico = max(abs(a) for a in amostras)
    rms_geral = math.sqrt(sum(a * a for a in amostras) / len(amostras))
    num, den = midi['time_sig']
    beats_compasso = num * 4.0 / den
    seg_compasso = beats_compasso * 60.0 / midi['bpm']
    n_compassos = max(1, int(math.ceil(
        max(dur_guia, dur_midi) / seg_compasso)))
    # espectro: janelas Hann de 2048, salto 8192 (~0,37 s a 22050 Hz)
    janela = 2048
    hann = [0.5 - 0.5 * math.cos(2 * math.pi * i / (janela - 1))
            for i in range(janela)]
    espec_compasso = defaultdict(lambda: [0.0, 0.0, 0.0, 0.0, 0])
    # acumuladores: soma_mag, soma_mag*freq, energia grave, aguda, quadros
    for inicio in range(0, max(1, len(amostras) - janela), 8192):
        trecho = [amostras[inicio + i] * hann[i] for i in range(janela)]
        mags = _fft_magnitudes(trecho)
        comp = int((inicio / sr) / seg_compasso)
        ac = espec_compasso[comp]
        for k, m in enumerate(mags):
            freq = k * sr / janela
            ac[0] += m
            ac[1] += m * freq
            if freq < 250:
                ac[2] += m * m
            elif freq > 4000:
                ac[3] += m * m
        ac[4] += 1
    compassos = []
    rms_lista = []
    for c in range(n_compassos):
        ini = int(c * seg_compasso * sr)
        fim = min(len(amostras), int((c + 1) * seg_compasso * sr))
        trecho = amostras[ini:fim]
        rms = (math.sqrt(sum(a * a for a in trecho) / len(trecho))
               if trecho else 0.0)
        rms_lista.append(rms)
        ac = espec_compasso.get(c)
        centroide = (ac[1] / ac[0]) if ac and ac[0] > 0 else None
        energia = (ac[2] + ac[3]) if ac else 0.0
        compassos.append(dict(
            compasso=c + 1,
            inicio_seg=round(c * seg_compasso, 3),
            rms_dbfs=_db(rms),
            centroide_hz=round(centroide) if centroide else None,
            energia_grave_pct=(round(100 * ac[2] / energia, 1)
                               if ac and energia > 0 else None),
            energia_aguda_pct=(round(100 * ac[3] / energia, 1)
                               if ac and energia > 0 else None)))
    audiveis = sorted(r for r in rms_lista if r > 1e-4)
    mediana = audiveis[len(audiveis) // 2] if audiveis else 0.0
    fatores = []
    for rms in rms_lista:
        if rms <= 1e-4 or mediana <= 0:
            fatores.append(1.0)
        else:
            db_rel = 20 * math.log10(rms / mediana)
            fatores.append(max(0.7, min(1.15,
                                        10 ** (db_rel * 0.35 / 20))))
    # suaviza com os vizinhos p/ não bombear compasso a compasso
    suaves = []
    for i, f in enumerate(fatores):
        viz = [fatores[j] for j in (i - 1, i, i + 1)
               if 0 <= j < len(fatores)]
        suaves.append(round(sum(viz) / len(viz), 3))
    for comp, fator in zip(compassos, suaves):
        comp['fator_mix'] = fator
    secoes = []
    for s in range(0, n_compassos, 4):
        grupo = compassos[s:s + 4]
        rms_sec = [rms_lista[c['compasso'] - 1] for c in grupo]
        rms_s = math.sqrt(sum(r * r for r in rms_sec)
                          / max(1, len(rms_sec)))
        cent = [c['centroide_hz'] for c in grupo if c['centroide_hz']]
        secoes.append(dict(
            secao=s // 4 + 1, compassos=[grupo[0]['compasso'],
                                         grupo[-1]['compasso']],
            inicio_seg=grupo[0]['inicio_seg'],
            rms_dbfs=_db(rms_s),
            centroide_hz=round(sum(cent) / len(cent)) if cent else None,
            fator_mix=round(sum(c['fator_mix'] for c in grupo)
                            / len(grupo), 3)))
    cent_geral = [c['centroide_hz'] for c in compassos
                  if c['centroide_hz']]
    # --- bateria do guia: envelopes grave (kick) e agudo/ruidoso
    # (snare/hat) por semicolcheia, filtros one-pole no domínio do
    # tempo (stdlib, O(n)). Fluxo = subida do envelope no passo.
    seg_passo = seg_compasso / (beats_compasso * 4)
    n_passos = max(1, int(dur_guia / seg_passo) + 1)
    env_grave = [0.0] * n_passos
    env_agudo = [0.0] * n_passos
    a_grave = 1.0 - math.exp(-2 * math.pi * 150 / sr)
    a_agudo = 1.0 - math.exp(-2 * math.pi * 3000 / sr)
    lp_grave = lp_agudo = 0.0
    bloco = max(1, int(sr * 0.01))
    for i, x in enumerate(amostras):
        lp_grave += a_grave * (x - lp_grave)
        lp_agudo += a_agudo * (x - lp_agudo)
        if i % bloco == 0:
            passo = min(n_passos - 1, int(i / sr / seg_passo))
            g = abs(lp_grave)
            a = abs(x - lp_agudo)
            if g > env_grave[passo]:
                env_grave[passo] = g
            if a > env_agudo[passo]:
                env_agudo[passo] = a

    def _picos_fluxo(env, limiar_rel):
        fluxo = [0.0] + [max(0.0, env[i] - env[i - 1])
                         for i in range(1, len(env))]
        ordenado = sorted(f for f in fluxo if f > 0)
        if not ordenado:
            return [], fluxo, 0.0
        mediana = ordenado[len(ordenado) // 2]
        p90 = ordenado[int(len(ordenado) * 0.9)]
        limiar = mediana + limiar_rel * max(1e-9, p90 - mediana)
        picos = []
        for i in range(1, len(fluxo) - 1):
            if fluxo[i] >= limiar and fluxo[i] >= fluxo[i - 1] \
                    and fluxo[i] >= fluxo[i + 1]:
                if picos and i - picos[-1] < 2:
                    if fluxo[i] > fluxo[picos[-1]]:
                        picos[-1] = i
                    continue
                picos.append(i)
        return picos, fluxo, limiar

    kicks_guia, fluxo_grave, _ = _picos_fluxo(env_grave, 0.55)
    snares_guia, fluxo_agudo, _ = _picos_fluxo(env_agudo, 0.65)
    # RMS por passo (loudness no onset, p/ dinâmica por nota)
    rms_passo = []
    amostras_por_passo = max(1, int(seg_passo * sr))
    for p in range(n_passos):
        trecho = amostras[p * amostras_por_passo:
                          (p + 1) * amostras_por_passo]
        rms_passo.append(
            math.sqrt(sum(a * a for a in trecho) / len(trecho))
            if trecho else 0.0)
    # snare de verdade costuma vir em contratempo e sem kick junto
    snares_guia = [s for s in snares_guia if s not in set(kicks_guia)]
    passos_compasso = max(1, int(round(beats_compasso * 4)))
    compassos_com_bat = len(set(
        s // passos_compasso for s in kicks_guia + snares_guia))
    forca_bat = min(1.0, (len(kicks_guia) + len(snares_guia))
                    / max(1.0, n_compassos * 4))
    bateria_guia = dict(
        forca=round(forca_bat, 3),
        kicks_detectados=len(kicks_guia),
        snares_detectados=len(snares_guia),
        compassos_com_bateria_pct=round(
            100.0 * compassos_com_bat / max(1, n_compassos), 1),
        metodo='envelope grave <150Hz (kick) e agudo/ruidoso '
               '>3kHz (snare/hat), picos de fluxo por semicolcheia')
    return dict(
        arquivo=os.path.basename(path), metodo=metodo,
        sample_rate=sr,
        duracao_guia_seg=round(dur_guia, 2),
        duracao_midi_seg=round(dur_midi, 2),
        diferenca_seg=round(diferenca, 2),
        aviso_duracao_divergente=bool(aviso),
        bpm_midi=round(midi['bpm'], 2),
        compasso='%d/%d' % midi['time_sig'],
        seg_por_compasso=round(seg_compasso, 3),
        pico_dbfs=_db(pico), rms_dbfs=_db(rms_geral),
        centroide_medio_hz=(round(sum(cent_geral) / len(cent_geral))
                            if cent_geral else None),
        compassos=compassos, secoes=secoes,
        bateria_detectada=bateria_guia,
        _fatores=suaves, _seg_compasso=seg_compasso,
        _rms_passo=rms_passo, _rms_compasso=rms_lista,
        _bat_guia=dict(kicks=kicks_guia,
                       snares=snares_guia,
                       env_agudo=env_agudo,
                       fluxo_grave=fluxo_grave,
                       fluxo_agudo=fluxo_agudo,
                       seg_passo=seg_passo))


def aplicar_mp3_mix(colocadas, hits, guia, midi):
    """Aplica a dinâmica do guia aos volumes, por compasso.

    Fator suave e limitado (0,7–1,15); melodia nunca cai abaixo de
    velocity 72 nem de fator 0,9 (piso audível). Devolve hits novos
    (cópias) e estatísticas do que mudou."""
    fatores = guia['_fatores']
    num, den = midi['time_sig']
    steps_compasso = max(1, int(round(num * 4.0 / den * 4)))

    def fator(step, funcao=None):
        comp = min(len(fatores) - 1, step // steps_compasso)
        f = fatores[comp] if fatores else 1.0
        if funcao == 'melodia':
            f = max(0.9, f)
        return f

    alteradas = 0
    usados = []
    for c in colocadas:
        f = fator(c['start_step'], c.get('funcao'))
        if abs(f - 1.0) < 0.005:
            continue
        antes = c['velocity']
        nova = int(round(antes * f))
        if c.get('funcao') == 'melodia':
            nova = max(72, nova)
        c['velocity'] = max(1, min(127, nova))
        if c['velocity'] != antes:
            alteradas += 1
            usados.append(f)
    hits_novos = []
    for alvo, passo, n, tipo in hits:
        f = fator(passo)
        copia = dict(n)
        if abs(f - 1.0) >= 0.005:
            copia['velocity'] = max(
                1, min(127, int(round(n['velocity'] * f))))
            if copia['velocity'] != n['velocity']:
                alteradas += 1
                usados.append(f)
        hits_novos.append((alvo, passo, copia, tipo))
    return hits_novos, dict(
        aplicado=True, notas_com_volume_alterado=alteradas,
        fator_minimo=round(min(usados), 3) if usados else 1.0,
        fator_maximo=round(max(usados), 3) if usados else 1.0,
        regra='fator por compasso a partir do RMS do guia vs mediana, '
              'suavizado com vizinhos, limitado a 0,7-1,15; melodia '
              'com piso velocity 72 e fator minimo 0,9')



def _bateria_do_guia(guia, midi, hits, total_steps, perfil,
                     offset_seg=0.0):
    """Bateria do MP3 guia: se o MIDI já tem bateria boa, só
    reforça o volume pela força detectada; se tem pouca/nenhuma e
    o guia tem bateria clara, infere padrão conservador alinhado
    à grade (kick/snare nos picos detectados, hat em colcheias
    onde há energia aguda contínua). Devolve (hits, info)."""
    bat = guia.get('_bat_guia') or {}
    resumo = guia.get('bateria_detectada') or {}
    forca = resumo.get('forca', 0.0)
    num, den = midi['time_sig']
    passos_compasso = max(1, int(round(num * 4.0 / den * 4)))
    n_compassos = max(1, total_steps // passos_compasso)
    tipos = Counter(t for _, _, _, t in hits)
    por_compasso = len(hits) / n_compassos
    tem_fundacao = tipos.get('kick', 0) >= n_compassos * 0.5 \
        and tipos.get('snare', 0) >= n_compassos * 0.25
    info = dict(forca_guia=forca, hits_midi=len(hits),
                hits_por_compasso=round(por_compasso, 2),
                inferidas=0, inferidas_por_tipo={},
                acao='nenhuma')
    if forca < 0.08:
        info['acao'] = 'guia sem bateria clara; nada inferido'
        return hits, info
    if tem_fundacao and por_compasso >= 2.0:
        # bateria do MIDI existe: reforço de volume proporcional
        fator = 1.0 + 0.18 * forca
        novos = []
        for alvo, passo, n, tipo in hits:
            copia = dict(n)
            copia['velocity'] = max(1, min(127, int(round(
                n['velocity'] * fator))))
            novos.append((alvo, passo, copia, tipo))
        info['acao'] = ('bateria do MIDI presente; volume reforçado '
                        'x%.2f pela força do guia' % fator)
        info['fator_volume'] = round(fator, 3)
        return novos, info
    # inferência conservadora
    prof = PERFIS[perfil]
    ocupados = set((a, p) for a, p, _, _ in hits)
    existentes = set((p, t) for _, p, _, t in hits)
    seg_passo = bat.get('seg_passo') or (60.0 / midi['bpm'] / 4)
    desloc = int(round(offset_seg / seg_passo)) if seg_passo else 0
    novos = list(hits)
    inferidas = Counter()

    def adicionar(passo_guia, tipo, pitch, velocity):
        passo = passo_guia - desloc
        if passo < 0 or passo >= total_steps:
            return
        if (passo, tipo) in existentes:
            return
        for alvo in prof['bateria_alvos'][tipo]:
            if (alvo, passo) not in ocupados:
                nota = dict(channel=9, pitch=pitch,
                            velocity=velocity, program=0,
                            start_step=passo, end_step=passo + 1,
                            cc7=127, cc11=127, inferida_do_guia=True)
                novos.append((alvo, passo, nota, tipo))
                ocupados.add((alvo, passo))
                existentes.add((passo, tipo))
                inferidas[tipo] += 1
                return

    for s in bat.get('kicks', []):
        adicionar(s, 'kick', 36, 98)
    for s in bat.get('snares', []):
        adicionar(s, 'snare', 38, 94)
    # hat em colcheias nos compassos com energia aguda contínua
    env_agudo = bat.get('env_agudo') or []
    if env_agudo:
        ordenado = sorted(env_agudo)
        limiar = ordenado[int(len(ordenado) * 0.75)]
        for comp in range(n_compassos):
            ini = comp * passos_compasso + desloc
            trecho = env_agudo[max(0, ini):ini + passos_compasso]
            if trecho and sum(trecho) / len(trecho) >= limiar:
                for passo in range(comp * passos_compasso,
                                   (comp + 1) * passos_compasso, 2):
                    adicionar(passo + desloc, 'hat_fechado', 42, 72)
    novos.sort(key=lambda h: (h[1], h[0]))
    info['inferidas'] = sum(inferidas.values())
    info['inferidas_por_tipo'] = dict(inferidas)
    info['acao'] = ('bateria fraca/ausente no MIDI e clara no guia: '
                    'padrão inferido dos picos do MP3 (kick/snare) '
                    '+ hat em colcheias onde há energia aguda')
    return novos, info


def _alertas_presenca(guia, infos):
    """Guia mostra energia que o arranjo não tem? Alerta, sem
    inventar instrumento sem fonte."""
    alertas = []
    familias = set(i['familia'] for i in infos.values()
                   if not i['bateria'])
    compassos = guia.get('compassos') or []
    agudas = [c['energia_aguda_pct'] for c in compassos
              if c.get('energia_aguda_pct') is not None]
    graves = [c['energia_grave_pct'] for c in compassos
              if c.get('energia_grave_pct') is not None]
    if agudas and sum(agudas) / len(agudas) > 55 and not familias & {
            'cordas', 'cordas_ensemble', 'cordas_solo', 'coro',
            'sino', 'celesta', 'pad'}:
        alertas.append(
            'guia com muita energia aguda (média %.0f%%) e o MIDI '
            'não tem cordas/coro/sino/pad: pode faltar uma camada '
            'aguda da gravação' % (sum(agudas) / len(agudas)))
    if graves and sum(graves) / len(graves) > 65 and not familias & \
            set(FAMILIAS_BAIXO):
        alertas.append(
            'guia com muita energia grave (média %.0f%%) e o MIDI '
            'não tem baixo: confira a fonte'
            % (sum(graves) / len(graves)))
    if not alertas:
        alertas.append('nenhuma camada óbvia do guia sem '
                       'correspondente no MIDI')
    return alertas


def _instrucoes_basic_pitch():
    sistema = platform.system()
    if sistema == 'Windows':
        cmd = 'py -m pip install "basic-pitch[onnx]"'
    else:
        cmd = "python3 -m pip install 'basic-pitch[onnx]'"
    return (
        'o transcritor Basic Pitch (Spotify) não está instalado, '
        'então o MID2MD não consegue transcrever áudio sem MIDI.\n'
        'Instale uma vez (recomendado Python 3.10/3.11; a variante '
        '[onnx] evita o TensorFlow pesado):\n'
        '    %s\n'
        'Depois rode o mesmo comando de novo. Alternativa sem '
        'instalar nada: forneça o .mid da música (com ou sem '
        '--mp3 guia.mp3).' % cmd)


def _achar_basic_pitch():
    """Devolve ('exe', caminho) ou ('modulo', python) ou None."""
    env = os.environ.get('MID2MD_BASIC_PITCH')
    if env and os.path.exists(env):
        return ('exe', env)
    exe = shutil.which('basic-pitch') or shutil.which('basic-pitch.exe')
    if exe:
        return ('exe', exe)
    aqui = os.path.dirname(os.path.abspath(__file__))
    bases = [aqui, os.path.dirname(aqui), os.getcwd()]
    for base in bases:
        for sub in (os.path.join('.venv-mp3', 'bin', 'basic-pitch'),
                    os.path.join('.venv-mp3', 'Scripts',
                                 'basic-pitch.exe')):
            cand = os.path.join(base, sub)
            if os.path.exists(cand):
                return ('exe', cand)
    try:
        import importlib.util
        if importlib.util.find_spec('basic_pitch'):
            return ('modulo', sys.executable)
    except (ImportError, ValueError):
        pass
    return None


def _rodar_basic_pitch(audio, dir_tmp):
    """Roda o Basic Pitch e devolve o caminho do .mid gerado."""
    achado = _achar_basic_pitch()
    if not achado:
        raise ErroUso(_instrucoes_basic_pitch())
    tipo, caminho = achado
    os.makedirs(dir_tmp, exist_ok=True)
    if tipo == 'exe':
        tentativas = [
            [caminho, '--model-serialization', 'onnx',
             '--save-midi', dir_tmp, audio],
            [caminho, '--save-midi', dir_tmp, audio]]
    else:
        codigo = (
            'import sys;'
            'from basic_pitch.inference import predict_and_save;'
            'from basic_pitch import ICASSP_2022_MODEL_PATH;'
            'predict_and_save([sys.argv[2]], sys.argv[1], True, '
            'False, False, False, ICASSP_2022_MODEL_PATH)')
        tentativas = [[caminho, '-c', codigo, dir_tmp, audio]]
    erro = None
    for cmd in tentativas:
        r = subprocess.run(cmd, stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, text=True)
        mids = [os.path.join(dir_tmp, f) for f in os.listdir(dir_tmp)
                if f.lower().endswith(('.mid', '.midi'))]
        if r.returncode == 0 and mids:
            return max(mids, key=os.path.getmtime)
        erro = (r.stderr or r.stdout or '')[-1500:]
    raise ErroUso('o Basic Pitch falhou ao transcrever %s:\n%s'
                  % (os.path.basename(audio), erro))


def _achar_demucs():
    env = os.environ.get('MID2MD_DEMUCS')
    if env and os.path.exists(env):
        return env
    exe = shutil.which('demucs') or shutil.which('demucs.exe')
    if exe:
        return exe
    aqui = os.path.dirname(os.path.abspath(__file__))
    bases = [aqui, os.path.dirname(aqui), os.getcwd()]
    for base in bases:
        for sub in (os.path.join('.venv-mp3', 'bin', 'demucs'),
                    os.path.join('.venv-mp3', 'Scripts', 'demucs.exe')):
            cand = os.path.join(base, sub)
            if os.path.exists(cand):
                return cand
    return None


MODELO_STEMS_PADRAO = 'htdemucs.yaml'
_STEMS_ESPERADOS = ('vocals', 'bass', 'drums', 'other',
                    'guitar', 'piano')


def _instrucoes_separar():
    sistema = platform.system()
    cmd = ('py -m pip install "audio-separator[cpu]"'
           if sistema == 'Windows'
           else "python3 -m pip install 'audio-separator[cpu]'")
    return (
        '--separar separa os stems (vocal/baixo/bateria/resto) com '
        'o Demucs htdemucs via audio-separator, que não está '
        'instalado.\nInstale uma vez (pesado: PyTorch + modelo '
        'baixado na primeira execução; em CPU a separação leva '
        'minutos por música e fica em cache):\n'
        '    %s\n'
        'Alternativa: pip install demucs (executável demucs '
        'clássico, também detectado). Sem separador, rode com '
        '--sem-separar e o Basic Pitch transcreve a mix inteira '
        '(rascunho pior: bateria some, baixo e melodia se '
        'misturam).' % cmd)


def _separador_disponivel():
    return bool(_achar_audio_separator() or _achar_demucs())


def _stems_cache_dir():
    env = os.environ.get('MID2MD_STEMS_CACHE')
    if env:
        return env
    if platform.system() == 'Windows':
        base = os.environ.get('LOCALAPPDATA') or os.path.expanduser('~')
        return os.path.join(base, 'mid2md', 'stems')
    return os.path.join(os.path.expanduser('~'), '.cache',
                        'mid2md', 'stems')


def _pasta_cache_stems(audio, modelo):
    stem = os.path.splitext(os.path.basename(audio))[0]
    modelo_stem = os.path.splitext(os.path.basename(modelo))[0]
    return os.path.join(
        _stems_cache_dir(),
        '%s-%s-%s' % (stem, _hash_arquivo(audio), modelo_stem))


def _stems_do_cache(pasta):
    stems = {}
    if os.path.isdir(pasta):
        for nome in _STEMS_ESPERADOS:
            cand = os.path.join(pasta, nome + '.wav')
            if os.path.exists(cand) and os.path.getsize(cand) > 0:
                stems[nome] = cand
    return stems


def _separar_stems(audio, modelo=MODELO_STEMS_PADRAO):
    """Áudio -> ({stem: caminho_wav}, info). Cache por hash+modelo.

    Caminho principal: Demucs htdemucs (vocal/baixo/bateria/resto)
    via audio-separator, o mesmo instalador do --vocal; caminho
    clássico: executável demucs, se for o que estiver instalado.
    Erro claro se nenhum separador existir — nunca arquivo falso."""
    pasta = _pasta_cache_stems(audio, modelo)
    stems = _stems_do_cache(pasta)
    if {'vocals', 'bass', 'drums', 'other'} <= set(stems):
        return stems, dict(metodo='cache', modelo=modelo,
                           pasta_cache=pasta, do_cache=True)
    exe_sep = _achar_audio_separator()
    exe_demucs = _achar_demucs()
    if not exe_sep and not exe_demucs:
        raise ErroUso(_instrucoes_separar())
    import tempfile
    os.makedirs(pasta, exist_ok=True)
    print('Stems: separando vocal/baixo/bateria/resto com Demucs '
          '(%s; pode levar minutos em CPU; fica em cache p/ as '
          'próximas execuções)...' % os.path.basename(modelo))
    with tempfile.TemporaryDirectory(prefix='mid2md-stems-') as tmp:
        if exe_sep:
            cmd = [exe_sep, os.path.abspath(audio),
                   '--model_filename', os.path.basename(modelo),
                   '--output_dir', tmp, '--output_format', 'WAV']
            if os.path.exists(modelo):
                cmd += ['--model_file_dir',
                        os.path.dirname(os.path.abspath(modelo))]
            metodo = ('Demucs %s via audio-separator'
                      % os.path.basename(modelo))
        else:
            nome_modelo = os.path.splitext(
                os.path.basename(modelo))[0]
            cmd = [exe_demucs, '-n', nome_modelo, '-o', tmp,
                   os.path.abspath(audio)]
            metodo = 'Demucs %s (executável demucs)' % nome_modelo
        r = subprocess.run(cmd, stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, text=True)
        achados = {}
        for raiz, _dirs, arquivos in os.walk(tmp):
            for f in arquivos:
                if not f.lower().endswith('.wav'):
                    continue
                baixo = f.lower()
                for nome in _STEMS_ESPERADOS:
                    if ('(%s)' % nome) in baixo or \
                            os.path.splitext(baixo)[0] == nome:
                        achados[nome] = os.path.join(raiz, f)
        if r.returncode != 0 or not achados:
            raise ErroUso(
                'a separação de stems falhou:\n%s'
                % (r.stderr or r.stdout or '')[-1500:])
        for nome, caminho in achados.items():
            shutil.copyfile(caminho,
                            os.path.join(pasta, nome + '.wav'))
    stems = _stems_do_cache(pasta)
    if not stems:
        raise ErroUso('a separação rodou mas não gerou stems '
                      'reconhecíveis em %s' % pasta)
    return stems, dict(metodo=metodo, modelo=modelo,
                       pasta_cache=pasta, do_cache=False)


def _ler_audio_mono_sr(path, sr_alvo=22050, ffmpeg=None):
    """Áudio -> amostras mono float na taxa alvo (ffmpeg ou stdlib)."""
    ffmpeg_bin = _achar_ferramenta('ffmpeg', ffmpeg, 'FFMPEG_BIN')
    if ffmpeg_bin:
        import tempfile
        fd, tmp = tempfile.mkstemp(suffix='.wav',
                                   prefix='mid2md-audio-')
        os.close(fd)
        try:
            _rodar([ffmpeg_bin, '-y', '-loglevel', 'error',
                    '-i', path, '-ac', '1', '-ar', str(sr_alvo),
                    '-codec:a', 'pcm_s16le', tmp])
            amostras, sr = _ler_wav_mono(tmp)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
        if sr == sr_alvo and amostras:
            return amostras, sr
    amostras, sr = _decodificar_guia(path, ffmpeg)
    if sr == sr_alvo:
        return amostras, sr
    if sr > sr_alvo:
        a = 1.0 - math.exp(-2 * math.pi * (sr_alvo / 2) / sr)
        lp = 0.0
        filtradas = []
        for x in amostras:
            lp += a * (x - lp)
            filtradas.append(lp)
        amostras = filtradas
    n_saida = int(len(amostras) * sr_alvo / sr)
    saida = []
    for i in range(n_saida):
        pos = i * sr / sr_alvo
        j = int(pos)
        frac = pos - j
        x0 = amostras[j]
        x1 = amostras[j + 1] if j + 1 < len(amostras) else x0
        saida.append(x0 + (x1 - x0) * frac)
    return saida, sr_alvo


def _envelope_fluxo(amostras, sr, janela_seg=0.01):
    """Envelope de energia + fluxo (subida) por janela de 10 ms."""
    passo = max(1, int(sr * janela_seg))
    env = []
    for i in range(0, len(amostras), passo):
        trecho = amostras[i:i + passo]
        env.append(math.sqrt(sum(x * x for x in trecho)
                             / max(1, len(trecho))))
    fluxo = [0.0] + [max(0.0, env[i] - env[i - 1])
                     for i in range(1, len(env))]
    return env, fluxo


def _estimar_bpm(path, ffmpeg=None):
    """Estima o BPM por autocorrelação do fluxo de onsets.

    Devolve (bpm, confianca) ou (None, 0). Faixa 40–180 BPM com
    preferência suave pela região 60–140 (oitava errada é o erro
    clássico; --bpm corrige)."""
    try:
        amostras, sr = _ler_audio_mono_sr(path, 22050, ffmpeg)
    except (ErroUso, RuntimeError, wave.Error, EOFError):
        return None, 0.0
    if len(amostras) < sr * 4:
        return None, 0.0
    _env, fluxo = _envelope_fluxo(amostras, sr)
    # realça onsets e tira a média
    media = sum(fluxo) / len(fluxo)
    f = [max(0.0, x - media) for x in fluxo]
    energia = sum(x * x for x in f)
    if energia <= 0:
        return None, 0.0
    melhor = (None, -1.0)
    for bpm10 in range(400, 1801, 5):
        bpm = bpm10 / 10.0
        lag = int(round(60.0 / bpm * 100))  # janelas de 10 ms
        if lag < 2 or lag >= len(f):
            continue
        soma = sum(f[i] * f[i - lag] for i in range(lag, len(f)))
        # harmônicos: metade/dobro do período também contam
        for mult, peso in ((2, 0.5), (3, 0.25)):
            lag2 = lag * mult
            if lag2 < len(f):
                soma += peso * sum(f[i] * f[i - lag2]
                                   for i in range(lag2, len(f)))
        preferencia = 1.0 - 0.25 * abs(math.log2(bpm / 95.0))
        score = soma / energia * max(0.4, preferencia)
        if score > melhor[1]:
            melhor = (bpm, score)
    if melhor[0] is None:
        return None, 0.0
    return round(melhor[0], 1), round(min(1.0, melhor[1]), 3)


def _detectar_bateria_stem(path, ffmpeg=None):
    """Stem de bateria -> hits [(ini_s, fim_s, pitch_gm, velocity)].

    Sem Basic Pitch: picos de fluxo em bandas grave (<150 Hz,
    kick), média/aguda ruidosa (snare) e aguda curta/fraca (hat),
    classificados pela razão de energia das bandas no ataque."""
    amostras, sr = _ler_audio_mono_sr(path, 22050, ffmpeg)
    if not amostras:
        return [], dict(hits=0, por_tipo={})
    a_grave = 1.0 - math.exp(-2 * math.pi * 150 / sr)
    a_medio = 1.0 - math.exp(-2 * math.pi * 1200 / sr)
    a_agudo = 1.0 - math.exp(-2 * math.pi * 5000 / sr)
    lp_g = lp_m = lp_a = 0.0
    bandas = [[], [], []]  # grave, medio, agudo (resíduo)
    passo = max(1, int(sr * 0.005))  # janelas de 5 ms
    acc = [0.0, 0.0, 0.0]
    cont = 0
    for x in amostras:
        lp_g += a_grave * (x - lp_g)
        lp_m += a_medio * (x - lp_m)
        lp_a += a_agudo * (x - lp_a)
        acc[0] += lp_g * lp_g
        acc[1] += (lp_m - lp_g) ** 2
        acc[2] += (x - lp_a) ** 2
        cont += 1
        if cont >= passo:
            for b in range(3):
                bandas[b].append(math.sqrt(acc[b] / cont))
            acc = [0.0, 0.0, 0.0]
            cont = 0
    n = min(len(b) for b in bandas)
    total = [bandas[0][i] + bandas[1][i] + bandas[2][i]
             for i in range(n)]
    fluxo = [0.0] + [max(0.0, total[i] - total[i - 1])
                     for i in range(1, n)]
    positivos = sorted(x for x in fluxo if x > 0)
    if not positivos:
        return [], dict(hits=0, por_tipo={})
    p50 = positivos[len(positivos) // 2]
    p90 = positivos[int(len(positivos) * 0.9)]
    # limiar calibrado contra bateria de referência: 0,35
    # gerava hit fantasma demais; 0,7 mantém kick/snare reais
    limiar = p50 + 0.7 * max(1e-9, p90 - p50)
    hits = []
    ultimo = -100
    for i in range(1, n - 1):
        if fluxo[i] < limiar or fluxo[i] < fluxo[i - 1] or \
                fluxo[i] < fluxo[i + 1]:
            continue
        if i - ultimo < 16:  # 80 ms entre hits
            if hits and fluxo[i] > hits[-1][3]:
                hits.pop()
            else:
                continue
        # energia das bandas no ataque (40 ms)
        fim = min(n, i + 8)
        e = [sum(bandas[b][i:fim]) for b in range(3)]
        soma_e = sum(e) or 1e-9
        frac_grave, frac_medio, frac_agudo = (e[0] / soma_e,
                                              e[1] / soma_e,
                                              e[2] / soma_e)
        forca = min(1.0, fluxo[i] / (p90 or 1e-9))
        if frac_grave >= 0.55:
            pitch, tipo = 36, 'kick'
        elif frac_agudo >= 0.12 and forca < 0.5:
            pitch, tipo = 42, 'hat_fechado'
        elif frac_medio >= 0.42:
            pitch, tipo = 38, 'snare'
        elif frac_agudo > frac_grave:
            pitch, tipo = 42, 'hat_fechado'
        else:
            pitch, tipo = 36, 'kick'
        ini = i * 0.005
        vel = int(round(55 + 65 * forca))
        hits.append((ini, ini + 0.12, pitch, max(1, min(127, vel)),
                     tipo, fluxo[i]))
        ultimo = i
    por_tipo = dict(Counter(h[4] for h in hits))
    notas = [(h[0], h[1], h[2], h[3]) for h in hits]
    return notas, dict(hits=len(notas), por_tipo=por_tipo,
                       metodo='picos de fluxo por banda no stem '
                              'de bateria (grave=kick, '
                              'médio/agudo=snare, agudo fraco=hat)')


def _filtrar_notas_papel(notas, papel):
    """Limpeza por papel das notas do Basic Pitch de um stem.

    notas: [(ini, fim, pitch, vel)]. Devolve (notas, removidas)."""
    antes = len(notas)
    if papel == 'vocals':
        notas = [n for n in notas
                 if 40 <= n[2] <= 88 and n[1] - n[0] >= 0.05]
    elif papel == 'bass':
        notas = [n for n in notas
                 if n[2] <= 60 and n[1] - n[0] >= 0.05]
        # baixo monofônico: em sobreposição fica a mais grave/forte
        notas.sort(key=lambda n: (n[0], n[2]))
        limpas = []
        for n in notas:
            if limpas and n[0] < limpas[-1][1] - 0.02:
                anterior = limpas[-1]
                if n[2] < anterior[2] or \
                        (n[2] == anterior[2] and n[3] > anterior[3]):
                    limpas[-1] = (anterior[0], max(anterior[1], n[1]),
                                  n[2], max(anterior[3], n[3]))
                continue
            limpas.append(n)
        notas = limpas
    else:  # other/guitar/piano: harmonia sem excesso
        notas = [n for n in notas
                 if 33 <= n[2] <= 96 and n[1] - n[0] >= 0.04]
        # teto de polifonia por onset: 4 notas mais fortes
        por_onset = defaultdict(list)
        for n in notas:
            por_onset[round(n[0], 2)].append(n)
        notas = []
        for grupo in por_onset.values():
            notas.extend(sorted(grupo, key=lambda n: -n[3])[:4])
        notas.sort(key=lambda n: (n[0], n[2]))
    return notas, antes - len(notas)


# ---------------------------------------------------------------------
# Vocal opcional no DualPCM (--vocal): separa a voz do MP3 guia com
# Mel-Band Roformer (audio-separator/UVR), toca a voz de verdade no
# PCM2 a 13.750 Hz em chunks por compasso, substituindo o instrumento
# que fazia o papel da voz (melodia FM + dobra/eco PSG) onde há vocal
# e devolvendo a melodia nos trechos instrumentais. Kick fica no
# PCM1; snare/tom/crash/clap migram p/ o noise nos compassos com voz
# e voltam ao PCM2 onde não há voz. Receita provada ouvindo o trecho
# do refrão (vazamento bem menor que extração por canal central).
# Desligado por padrão; sem --vocal nada muda.
# ---------------------------------------------------------------------

MODELO_VOCAL_PADRAO = 'vocals_mel_band_roformer.ckpt'


def _instrucoes_vocal():
    sistema = platform.system()
    cmd = ('py -m pip install "audio-separator[cpu]"'
           if sistema == 'Windows'
           else "python3 -m pip install 'audio-separator[cpu]'")
    return (
        '--vocal separa a voz do guia com Mel-Band Roformer '
        '(audio-separator/UVR), que não está instalado.\n'
        'Instale uma vez (pesado: PyTorch + modelo de ~913 MB '
        'baixado na primeira execução; em CPU a separação leva '
        'minutos por música):\n'
        '    %s\n'
        'Depois rode o mesmo comando de novo. Alternativas: '
        '--vocal-stem voz.wav se você já tem a voz separada, ou '
        'rode sem --vocal (a melodia FM faz o papel da voz).' % cmd)


def _achar_audio_separator():
    """Devolve caminho do executável audio-separator ou None."""
    env = os.environ.get('MID2MD_AUDIO_SEPARATOR')
    if env and os.path.exists(env):
        return env
    exe = (shutil.which('audio-separator')
           or shutil.which('audio-separator.exe'))
    if exe:
        return exe
    aqui = os.path.dirname(os.path.abspath(__file__))
    bases = [aqui, os.path.dirname(aqui), os.getcwd()]
    for base in bases:
        for venv in ('.venv-vocal', '.venv-mp3', '.venv'):
            for sub in (os.path.join(venv, 'bin', 'audio-separator'),
                        os.path.join(venv, 'Scripts',
                                     'audio-separator.exe')):
                cand = os.path.join(base, sub)
                if os.path.exists(cand):
                    return cand
    return None


def _vocal_cache_dir():
    env = os.environ.get('MID2MD_VOCAL_CACHE')
    if env:
        return env
    if platform.system() == 'Windows':
        base = os.environ.get('LOCALAPPDATA') or os.path.expanduser('~')
        return os.path.join(base, 'mid2md', 'vocal')
    return os.path.join(os.path.expanduser('~'), '.cache',
                        'mid2md', 'vocal')


def _hash_arquivo(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for bloco in iter(lambda: f.read(1 << 20), b''):
            h.update(bloco)
    return h.hexdigest()[:16]


def _caminho_cache_vocal(guia, modelo):
    stem = os.path.splitext(os.path.basename(guia))[0]
    modelo_stem = os.path.splitext(os.path.basename(modelo))[0]
    return os.path.join(
        _vocal_cache_dir(),
        '%s-%s-%s-vocals.wav' % (stem, _hash_arquivo(guia),
                                 modelo_stem))


def _separar_vocal(guia, modelo):
    """Guia -> (caminho do stem vocal, veio_do_cache).

    Cache por hash do guia + modelo: separar de novo a mesma música
    com o mesmo modelo não repete a inferência longa."""
    cache = _caminho_cache_vocal(guia, modelo)
    if os.path.exists(cache) and os.path.getsize(cache) > 0:
        return cache, True
    exe = _achar_audio_separator()
    if not exe:
        raise ErroUso(_instrucoes_vocal())
    import tempfile
    os.makedirs(os.path.dirname(cache), exist_ok=True)
    print('Vocal: separando a voz do guia com Mel-Band Roformer '
          '(pode levar minutos em CPU; fica em cache p/ as '
          'próximas execuções)...')
    with tempfile.TemporaryDirectory(prefix='mid2md-vocal-') as tmp:
        cmd = [exe, os.path.abspath(guia),
               '--model_filename', os.path.basename(modelo),
               '--output_dir', tmp, '--output_format', 'WAV']
        if os.path.exists(modelo):
            cmd += ['--model_file_dir',
                    os.path.dirname(os.path.abspath(modelo))]
        r = subprocess.run(cmd, stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, text=True)
        stems = [os.path.join(tmp, f) for f in os.listdir(tmp)
                 if '(vocals)' in f.lower()
                 and f.lower().endswith('.wav')]
        if r.returncode != 0 or not stems:
            raise ErroUso(
                'a separação vocal (audio-separator) falhou:\n%s'
                % (r.stderr or r.stdout or '')[-1500:])
        shutil.copyfile(max(stems, key=os.path.getmtime), cache)
    return cache, False


def _ler_vocal_pcm(path, ffmpeg=None):
    """Stem vocal -> amostras mono float já a 13.750 Hz.

    Com ffmpeg, o resample é dele (qualidade melhor); sem ffmpeg,
    lê o .wav com a stdlib e reamostra por interpolação linear com
    passa-baixa simples antes de decimar."""
    ffmpeg_bin = _achar_ferramenta('ffmpeg', ffmpeg, 'FFMPEG_BIN')
    if ffmpeg_bin:
        import tempfile
        fd, tmp = tempfile.mkstemp(suffix='.wav',
                                   prefix='mid2md-vocal-')
        os.close(fd)
        try:
            _rodar([ffmpeg_bin, '-y', '-loglevel', 'error',
                    '-i', path, '-ac', '1', '-ar', str(SR_VOCAL),
                    '-codec:a', 'pcm_s16le', tmp])
            amostras, sr = _ler_wav_mono(tmp)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
        if sr == SR_VOCAL and amostras:
            return amostras
    amostras, sr = _ler_wav_mono(path)
    if sr == SR_VOCAL:
        return amostras
    if sr > SR_VOCAL:  # anti-alias simples antes de decimar
        a = 1.0 - math.exp(-2 * math.pi * (SR_VOCAL / 2) / sr)
        lp = 0.0
        filtradas = []
        for x in amostras:
            lp += a * (x - lp)
            filtradas.append(lp)
        amostras = filtradas
    n_saida = int(len(amostras) * SR_VOCAL / sr)
    saida = []
    for i in range(n_saida):
        pos = i * sr / SR_VOCAL
        j = int(pos)
        frac = pos - j
        x0 = amostras[j]
        x1 = amostras[j + 1] if j + 1 < len(amostras) else x0
        saida.append(x0 + (x1 - x0) * frac)
    return saida


def _alinhamento_fino_guia(guia, midi, offset_seg, ffmpeg=None):
    """Offset fino (<1 s) + deriva guia x MIDI, por onsets.

    O modo estrito só aplica offset >= 1 s em quadros de 0,5 s; um
    guia 0,37 s adiantado (Oversoul, ouvido do Athrio 29/12/2026:
    "voz não sincronizada nem adaptada ao andamento") passava como
    offset 0 e a voz cantava quase um beat antes da banda, com
    deriva de ~47 ms ao longo da música. Aqui o fluxo de energia
    do guia (saltos de 10 ms) é correlacionado com o envelope de
    onsets do MIDI em janelas de 30 s; o ajuste linear lag(t)
    (guia = MIDI + offset_seg + lag) alimenta a leitura dos chunks
    vocais compasso a compasso, com esticamento proporcional à
    deriva (sem mudar o tom de forma audível: deriva < 0,2%).
    Sem correlação confiável, lag = 0 (comportamento anterior)."""
    vazio = dict(offset_fino_seg=0.0, deriva=0.0,
                 deriva_ms_por_min=0.0, janelas=[],
                 correlacao_global=0.0,
                 metodo='sem correlação confiável; lag 0')
    try:
        amostras, sr, _metodo = _decodificar_guia(guia, ffmpeg)
    except ErroUso:
        return vazio
    if not amostras or sr <= 0:
        return vazio
    hop = 0.01
    n = int(len(amostras) / sr / hop)
    if n < 3000:
        return vazio
    energia = []
    for i in range(n):
        # índices exatos por salto (int(sr*hop) acumularia deriva
        # de ~0,5 s ao longo da música e mataria a correlação)
        ini = int(i * hop * sr)
        fim = int((i + 1) * hop * sr)
        trecho = amostras[ini:fim]
        energia.append(math.sqrt(
            sum(x * x for x in trecho) / max(1, len(trecho))))
    fluxo = [0.0] + [max(0.0, math.log(energia[i] + 1e-6)
                          - math.log(energia[i - 1] + 1e-6))
                     for i in range(1, n)]
    onsets = [0.0] * n
    for nota in midi['notes']:
        t = _tick_para_seg(midi, nota['start_tick'])
        i = int(t / hop)
        if 0 <= i < n:
            onsets[i] += nota['velocity'] / 127.0
    def _suavizar(v):
        return [(v[max(0, i - 1)] + v[i]
                 + v[min(len(v) - 1, i + 1)]) / 3.0
                for i in range(len(v))]
    fluxo = _suavizar(fluxo)
    onsets = _suavizar(onsets)
    base = int(round(offset_seg / hop))

    def _melhor_lag(t0, t1):
        a, b = int(t0 / hop), int(t1 / hop)
        melhor = (0.0, 0)
        for lag in range(-100, 101):
            g = fluxo[a + base + lag:b + base + lag]
            v = onsets[a:b]
            if len(g) != len(v) or len(g) < 100:
                continue
            mg = sum(g) / len(g)
            mv = sum(v) / len(v)
            num = sum((x - mg) * (y - mv) for x, y in zip(g, v))
            den = math.sqrt(
                sum((x - mg) ** 2 for x in g)
                * sum((y - mv) ** 2 for y in v)) or 1e-9
            corr = num / den
            if corr > melhor[0]:
                melhor = (corr, lag)
        return melhor  # (correlação, lag em saltos de 10 ms)

    dur = min(n * hop, midi['duration_sec'] + abs(offset_seg))
    corr_global, lag_global = _melhor_lag(5.0, max(10.0, dur - 5.0))
    if corr_global < 0.12:
        vazio['correlacao_global'] = round(corr_global, 3)
        return vazio
    janelas = []
    t = 0.0
    while t + 30.0 <= dur:
        corr, lag = _melhor_lag(t, t + 30.0)
        if corr >= 0.12 and abs(lag - lag_global) <= 20:
            janelas.append(dict(inicio_seg=round(t, 1),
                                lag_seg=round(lag * hop, 3),
                                correlacao=round(corr, 3)))
        t += 30.0
    if len(janelas) >= 3:
        # ajuste linear ponderado pela correlação: lag = a + b*t
        pesos = [j['correlacao'] for j in janelas]
        ts = [j['inicio_seg'] + 15.0 for j in janelas]
        ls = [j['lag_seg'] for j in janelas]
        sw = sum(pesos)
        mt = sum(p * x for p, x in zip(pesos, ts)) / sw
        ml = sum(p * y for p, y in zip(pesos, ls)) / sw
        den = sum(p * (x - mt) ** 2 for p, x in zip(pesos, ts))
        deriva = (sum(p * (x - mt) * (y - ml)
                      for p, x, y in zip(pesos, ts, ls)) / den
                  if den else 0.0)
        deriva = max(-0.002, min(0.002, deriva))
        a = ml - deriva * mt
    else:
        a, deriva = lag_global * hop, 0.0
    a = max(-1.0, min(1.0, a))
    return dict(
        offset_fino_seg=round(a, 3), deriva=round(deriva, 6),
        deriva_ms_por_min=round(deriva * 60000.0, 1),
        janelas=janelas,
        correlacao_global=round(corr_global, 3),
        metodo='fluxo de energia do guia x onsets do MIDI, '
               'janelas de 30 s, lag linear lag(t); chunk vocal '
               'lê o guia em offset + compasso + lag(t) e estica '
               'pela deriva')


def _preparar_vocal(guia, modelo, stem_pronto, midi, offset_seg,
                    n_compassos, limiar_rel, ffmpeg=None):
    """Separa (ou reaproveita) a voz e monta chunks por compasso.

    Devolve (chunks {compasso: bytes u8}, info). Compasso c do
    arranjo lê a voz do guia em offset_seg + c * seg_compasso +
    lag fino(t), com esticamento pela deriva medida
    (_alinhamento_fino_guia): a voz entra no andamento do arranjo,
    não no relógio cru do arquivo do guia. Mapa vocal: RMS do
    compasso >= limiar_rel * maior RMS e acima de um piso absoluto
    (guia instrumental não vira "vocal" de ruído)."""
    if stem_pronto:
        if not os.path.exists(stem_pronto):
            raise ErroUso('--vocal-stem não encontrado: %s'
                          % stem_pronto)
        stem_path, do_cache, metodo = (
            stem_pronto, False, 'stem fornecido (--vocal-stem)')
    else:
        stem_path, do_cache = _separar_vocal(guia, modelo)
        metodo = ('Mel-Band Roformer (%s) via audio-separator'
                  % os.path.basename(modelo))
    amostras = _ler_vocal_pcm(stem_path, ffmpeg=ffmpeg)
    if not amostras:
        raise ErroUso('stem vocal vazio ou ilegível: %s' % stem_path)
    num, den = midi['time_sig']
    seg_compasso = num * 4.0 / den * 60.0 / midi['bpm']
    amostras_compasso = int(round(seg_compasso * SR_VOCAL))
    # sincronia fina: offset <1 s + deriva do guia contra o MIDI
    alinhamento = _alinhamento_fino_guia(
        guia if guia and os.path.exists(guia) else stem_path,
        midi, offset_seg, ffmpeg=ffmpeg)
    lag0 = alinhamento['offset_fino_seg']
    deriva = alinhamento['deriva']

    def _trecho_alinhado(fonte, c):
        """Compasso c da voz no andamento do arranjo: lê a fonte
        em offset + c*seg + lag(c*seg), esticando pela deriva.
        Devolve (trecho, amostras_válidas_da_fonte)."""
        t_arr = c * seg_compasso
        ini_seg = offset_seg + t_arr + lag0 + deriva * t_arr
        ini = ini_seg * SR_VOCAL
        passo = (1.0 + deriva)  # amostras fonte por amostra saída
        trecho = []
        validas = 0
        for i in range(amostras_compasso):
            pos = ini + i * passo
            j = int(math.floor(pos))
            if j < 0 or j >= len(fonte):
                trecho.append(0.0)
            else:
                validas += 1
                frac = pos - j
                x0 = fonte[j]
                x1 = fonte[j + 1] if j + 1 < len(fonte) else x0
                trecho.append(x0 + (x1 - x0) * frac)
        return trecho, validas

    rms_compassos = []
    for c in range(n_compassos):
        trecho, validas = _trecho_alinhado(amostras, c)
        # RMS sobre a parte que existe na fonte (como antes do
        # alinhamento fino: zero de preenchimento não rebaixa o
        # mapa vocal dos compassos da borda)
        rms = math.sqrt(sum(x * x for x in trecho)
                        / validas) if validas else 0.0
        rms_compassos.append(rms)
    maior = max(rms_compassos) if rms_compassos else 0.0
    limiar = max(0.008, limiar_rel * maior)
    sementes = [c for c, r in enumerate(rms_compassos) if r >= limiar]
    # Frase vocal com histerese: o limiar alto acha o núcleo da
    # frase; a frase se estende pelos compassos vizinhos com voz
    # mais fraca (respiro, entrada/saída da frase) até o RMS cair
    # abaixo de 15% do pico, e um compasso único de pausa entre
    # dois compassos cantados entra na frase. Sem isso o sax
    # preenchia os respiros e competia com a voz (Oversoul:
    # compassos 1, 7, 9, 24, 61 com voz abaixo do limiar e sax
    # tocando). Onde há frase, só voz; sax só em trecho
    # instrumental de verdade.
    limiar_frase = max(0.008, 0.15 * maior)
    frase = set(sementes)
    for c in sementes:
        for passo_dir in (-1, 1):
            d = c + passo_dir
            while 0 <= d < n_compassos and d not in frase and \
                    rms_compassos[d] >= limiar_frase:
                frase.add(d)
                d += passo_dir
    for c in range(1, n_compassos - 1):
        if c not in frase and c - 1 in frase and c + 1 in frase:
            frase.add(c)  # respiro de 1 compasso dentro da frase
    com_vocal = sorted(frase)
    compassos_frase = [c for c in com_vocal if c not in sementes]
    if not com_vocal:
        raise ErroUso(
            '--vocal não achou voz no guia (maior RMS por compasso '
            '%.4f, limiar %.4f). Confira se o guia é a música com '
            'vocal, ou baixe --vocal-limiar.' % (maior, limiar))
    # compressão suave + saturação (receita da prova: inteligibilidade
    # no PCM de 13.750 Hz sem estourar), normaliza p/ 0.95
    v = list(amostras)
    janela = max(1, int(0.05 * SR_VOCAL))
    for i in range(0, len(v), janela):
        trecho = v[i:i + janela]
        rms = math.sqrt(sum(x * x for x in trecho)
                        / len(trecho)) + 1e-6
        ganho = min(4.0, max(0.5, 0.22 / rms)) if rms > 0.01 else 1.0
        if ganho != 1.0:
            v[i:i + janela] = [x * ganho for x in trecho]
    norm = math.tanh(2.8)
    v = [math.tanh(2.8 * x) / norm for x in v]
    pico = max(abs(x) for x in v) or 1.0
    escala = 0.95 / pico
    chunks = {}
    fade = max(1, int(0.005 * SR_VOCAL))
    for c in com_vocal:
        trecho, _validas = _trecho_alinhado(v, c)
        dados = bytearray(amostras_compasso)
        for i, x in enumerate(trecho):
            g = 1.0
            if i < fade:
                g = i / fade
            elif i >= amostras_compasso - fade:
                g = (amostras_compasso - 1 - i) / fade
            dados[i] = max(0, min(255, round(
                128 + 127 * x * escala * g)))
        chunks[c] = bytes(dados)
    info = dict(
        aplicado=True, metodo=metodo,
        modelo=os.path.basename(modelo) if not stem_pronto else None,
        stem_do_cache=bool(do_cache),
        limiar_relativo=limiar_rel,
        limiar_rms=round(limiar, 4),
        limiar_frase_rms=round(limiar_frase, 4),
        compassos_frase_histerese=[c + 1 for c in compassos_frase],
        regra_frase=('núcleo RMS >= limiar; frase estende p/ '
                     'vizinhos com RMS >= 15% do pico e cobre '
                     'respiro de 1 compasso — onde há frase só '
                     'voz, melodia FM fora'),
        compassos_total=n_compassos,
        compassos_com_vocal=[c + 1 for c in com_vocal],
        compassos_sem_vocal=[c + 1 for c in range(n_compassos)
                             if c not in chunks],
        rms_vocal_por_compasso=[round(r, 4) for r in rms_compassos],
        alinhamento_fino=alinhamento,
        sample_vocal_bytes=sum(len(d) for d in chunks.values()),
        taxa_hz=SR_VOCAL, canal='PCM2',
        limites=[
            'voz a 13.750 Hz (DualPCM): corpo presente, brilho e '
            'sibilância acima de ~6,9 kHz cortados — lo-fi de chip',
            'sample vocal da música inteira tem megabytes: cabe em '
            '.vgm/demonstração, não em ROM de época; p/ jogo, frase '
            'curta cantada é o caminho',
            'direitos da voz extraída são de quem a gravou: uso '
            'privado/estudo, publicar é decisão e risco do usuário'])
    return chunks, info


def _aplicar_vocal(colocadas, hits, chunks, steps_compasso,
                   perfil='dualpcm'):
    """Substitui a melodia pela voz e migra a bateria do PCM2.

    Onde há vocal: melodia FM, contramelodia, harmonia de família
    solista em registro agudo (sax/reed/brass/metais/cordas solo —
    soa como outro solista competindo com a voz) e dobra de melodia
    PSG saem (a voz de verdade assume o papel dela, sem dobrar nem
    alternar); snare/tom/crash/clap
    do PCM2 migram p/ o noise, vencendo hat/ride no mesmo passo.
    Onde não há vocal: nada muda (melodia volta, snare no PCM2)."""
    prof = PERFIS[perfil]
    noise_idx = prof['noise_idx']
    compassos_vocal = set(chunks)
    removidas = truncadas = dobras_removidas = 0
    contra_removidas = harmonia_solista_removidas = 0
    solo_rebaixado = 0
    familias_solistas = ('sax', 'reed', 'brass', 'trompete',
                         'trombone', 'clarinete', 'flauta',
                         'cordas_solo', 'lead', 'lead_soft')
    novas_colocadas = []
    for c in colocadas:
        # solo de guitarra detectado sobre compasso cantado não é
        # solo: volta a acompanhamento (sem volume de melodia,
        # sem dobra) p/ não competir com a voz
        if c.get('solo_guitarra') and \
                c['start_step'] // steps_compasso in compassos_vocal:
            c = dict(c, solo_guitarra=False)
            solo_rebaixado += 1
        comp_ini = c['start_step'] // steps_compasso
        comp_fim = (c['end_step'] - 1) // steps_compasso
        eh_dobra = (c.get('preenchimento') or {}).get('tipo') == \
            'dobra_melodia_psg2'
        # linha solista além da melodia: contramelodia inteira e
        # harmonia de família solista aguda também competem com a
        # voz (Oversoul: cordas synth da contramelodia e brass
        # agudo soavam como sax sobre/alternando com a frase, mesmo
        # com as 477 notas do sax removidas)
        eh_contra = c['funcao'] == 'contramelodia'
        eh_harmonia_solista = (
            c['funcao'] == 'harmonia' and c['pitch'] >= 62 and
            familia_do_programa(c.get('program') or 0)
            in familias_solistas)
        if c['funcao'] != 'melodia' and not eh_dobra and \
                not eh_contra and not eh_harmonia_solista:
            novas_colocadas.append(c)
            continue
        if not any(comp in compassos_vocal
                   for comp in range(comp_ini, comp_fim + 1)):
            novas_colocadas.append(c)
            continue
        if eh_dobra:
            dobras_removidas += 1
            continue
        if comp_ini in compassos_vocal:
            if eh_contra:
                contra_removidas += 1
            elif eh_harmonia_solista:
                harmonia_solista_removidas += 1
            else:
                removidas += 1
            continue
        # começou em compasso instrumental e invade o vocal: trunca
        primeiro_vocal = min(comp for comp in compassos_vocal
                             if comp_ini < comp <= comp_fim)
        c = dict(c, end_step=primeiro_vocal * steps_compasso)
        if c['end_step'] > c['start_step']:
            truncadas += 1
            novas_colocadas.append(c)
        elif eh_contra:
            contra_removidas += 1
        elif eh_harmonia_solista:
            harmonia_solista_removidas += 1
        else:
            removidas += 1
    # bateria: PCM2 (alvo 6) -> noise nos compassos com vocal
    prioridade = {'snare': 95, 'crash': 90, 'clap': 85, 'tom': 75,
                  'hat_aberto': 70, 'hat_fechado': 65, 'ride': 60,
                  'perc_noise': 50, 'perc': 45, 'kick': 100,
                  'mod_pcm': 110}
    por_chave = {}
    migrados = sobre_hat = descartados = 0
    for alvo, passo, n, tipo in hits:
        if alvo == 6 and passo // steps_compasso in compassos_vocal:
            # sample de programa (Impact Hit) não vai p/ o noise:
            # ocupa o PCM1 no compasso com voz (vence o kick)
            alvo = 5 if tipo == 'mod_pcm' else noise_idx
            migrados += 1
            chave = (alvo, passo)
            if chave in por_chave:
                outro_tipo = por_chave[chave][3]
                if prioridade.get(tipo, 0) > \
                        prioridade.get(outro_tipo, 0):
                    if outro_tipo in ('hat_fechado', 'hat_aberto',
                                      'ride'):
                        sobre_hat += 1
                    por_chave[chave] = (alvo, passo, n, tipo)
                descartados += 1
                continue
            por_chave[chave] = (alvo, passo, n, tipo)
        else:
            chave = (alvo, passo)
            if chave in por_chave:
                # hit migrado já ocupou o noise neste passo: a
                # prioridade decide (snare vence hat/ride)
                outro_tipo = por_chave[chave][3]
                if prioridade.get(tipo, 0) > \
                        prioridade.get(outro_tipo, 0):
                    por_chave[chave] = (alvo, passo, n, tipo)
                elif tipo in ('hat_fechado', 'hat_aberto', 'ride'):
                    sobre_hat += 1
                descartados += 1
                continue
            por_chave[chave] = (alvo, passo, n, tipo)
    novos_hits = [por_chave[k] for k in sorted(por_chave)]
    info = dict(
        notas_melodia_fm_removidas=removidas,
        notas_contramelodia_removidas_sobre_vocal=contra_removidas,
        notas_harmonia_solista_removidas_sobre_vocal=(
            harmonia_solista_removidas),
        solo_guitarra_rebaixado_sobre_vocal=solo_rebaixado,
        notas_melodia_fm_truncadas=truncadas,
        dobras_melodia_psg_removidas=dobras_removidas,
        bateria_migrada_pcm2_para_noise=migrados,
        bateria_sobre_hat_ride=sobre_hat,
        bateria_descartada_conflito_noise=descartados,
        bateria_destino='kick no PCM1; snare/tom/crash/clap no '
                        'noise onde há vocal e no PCM2 onde não há; '
                        'vocal no PCM2')
    return novas_colocadas, novos_hits, info


def _tick_para_seg(midi, tick):
    seg = 0.0
    eventos = midi['tempo_events']
    for i, (t, us) in enumerate(eventos):
        nxt = eventos[i + 1][0] if i + 1 < len(eventos) else tick
        if tick <= t:
            break
        seg += (min(tick, nxt) - t) / midi['ppq'] * us / 1e6
        if tick <= nxt:
            break
    return seg


def _vlq_bytes(valor):
    partes = [valor & 0x7F]
    valor >>= 7
    while valor:
        partes.append(0x80 | (valor & 0x7F))
        valor >>= 7
    return bytes(reversed(partes))


def _escrever_midi_junto(trilhas, path, bpm=120.0):
    """Junta trilhas transcritas num MIDI formato 1, ppq 480.

    trilhas: [{nome, canal, programa, notas:[(ini_s, fim_s, pitch,
    velocity)]}]. O andamento gravado é o estimado da gravação (ou
    --bpm), p/ a grade de semicolcheia do arranjador cair no tempo
    da música; os tempos em segundos são preservados."""
    ppq = 480
    tick_seg = ppq * bpm / 60.0
    us_beat = int(round(60e6 / bpm))
    chunks = []
    meta = (b'\x00\xff\x03' + bytes([6]) + b'MID2MD'
            + b'\x00\xff\x51\x03' + us_beat.to_bytes(3, 'big')
            + b'\x00\xff\x58\x04\x04\x02\x18\x08'  # 4/4
            + b'\x00\xff\x2f\x00')
    chunks.append(b'MTrk' + struct.pack('>I', len(meta)) + meta)
    for trilha in trilhas:
        canal = trilha['canal'] & 0x0F
        eventos = [(0, bytes([0xC0 | canal, trilha['programa'] & 0x7F]))]
        nome = trilha['nome'].encode('utf-8', 'replace')[:40]
        eventos.append((0, b'\xff\x03' + bytes([len(nome)]) + nome))
        for ini, fim, pitch, vel in trilha['notas']:
            t_ini = int(round(ini * tick_seg))
            t_fim = max(t_ini + 1, int(round(fim * tick_seg)))
            eventos.append((t_ini, bytes(
                [0x90 | canal, pitch & 0x7F, max(1, min(127, vel))])))
            eventos.append((t_fim, bytes([0x80 | canal, pitch & 0x7F,
                                          0])))
        eventos.sort(key=lambda e: (e[0], e[1][0] & 0xF0))
        dados = bytearray()
        ultimo = 0
        for tick, msg in eventos:
            dados += _vlq_bytes(max(0, tick - ultimo))
            dados += msg
            ultimo = tick
        dados += b'\x00\xff\x2f\x00'
        chunks.append(b'MTrk' + struct.pack('>I', len(dados))
                      + bytes(dados))
    cab = b'MThd' + struct.pack('>IHHH', 6, 1, len(chunks), ppq)
    with open(path, 'wb') as f:
        f.write(cab + b''.join(chunks))


# stem -> (canal MIDI, programa GM, nome com dica de função).
# Os nomes carregam a dica que o classificador usa (vocal/melodia,
# baixo, harmonia, bateria): a função de cada stem é conhecida,
# não precisa ser adivinhada pela notabilidade.
_STEM_MAPA = {'vocals': (0, 52, 'vocal melodia (coro)'),
              'other': (1, 0, 'other harmonia (piano)'),
              'bass': (2, 33, 'bass baixo'),
              'guitar': (3, 27, 'guitar ritmica'),
              'piano': (4, 0, 'piano harmonia'),
              'drums': (9, 0, 'drums bateria')}


def transcrever_audio(entrada, dir_saida, separar=None,
                      modelo_stems=MODELO_STEMS_PADRAO,
                      bpm_override=None, ffmpeg=None):
    """Áudio sem MIDI -> transcrito.mid na saída + info.

    separar: True = stems exigidos (erro claro sem separador);
    False = Basic Pitch na mix inteira; None = padrão inteligente
    (stems se houver separador instalado, senão mix com aviso
    declarado). Com stems, cada papel é transcrito no seu lugar:
    vocal->melodia, baixo->baixo monofônico grave, resto->
    harmonia, bateria->onsets detectados do stem (sem Basic
    Pitch). O andamento é estimado do stem de bateria (ou da mix)
    p/ a grade cair no tempo; --bpm manda."""
    import tempfile
    os.makedirs(dir_saida, exist_ok=True)
    destino = os.path.join(dir_saida, 'transcrito.mid')
    if separar is None:
        separar = _separador_disponivel()
        padrao_automatico = True
    else:
        padrao_automatico = False
    if not separar:
        with tempfile.TemporaryDirectory(prefix='mid2md-bp-') as tmp:
            mid = _rodar_basic_pitch(entrada, tmp)
            shutil.copyfile(mid, destino)
        midi = parse_midi(destino)
        aviso = ('transcrição automática é rascunho: confira e '
                 'corrija o transcrito.mid (mix densa erra, bateria '
                 'não é transcrita, grade de andamento do '
                 'transcritor)')
        if padrao_automatico:
            aviso = ('sem separador de stems instalado, o Basic '
                     'Pitch transcreveu a MIX inteira (rascunho '
                     'pior). Instale audio-separator[cpu] p/ o '
                     'modo com stems virar o padrão. ' + aviso)
        return destino, dict(
            tipo='audio_transcrito', arquivo=os.path.basename(entrada),
            transcritor='Basic Pitch (Spotify)', separar=False,
            padrao_automatico=padrao_automatico,
            transcrito='transcrito.mid',
            notas_transcritas=len(midi['notes']),
            aviso=aviso)
    stems, sep_info = _separar_stems(entrada, modelo_stems)
    # andamento: --bpm manda; senão estima do stem de bateria
    # (onsets mais limpos) ou da mix
    if bpm_override:
        bpm, bpm_info = float(bpm_override), dict(
            fonte='--bpm', confianca=1.0)
    else:
        fonte_bpm = stems.get('drums') or entrada
        bpm_est, conf = _estimar_bpm(fonte_bpm, ffmpeg)
        if bpm_est:
            bpm = bpm_est
            bpm_info = dict(fonte='estimado do stem de bateria'
                            if 'drums' in stems else
                            'estimado da mix',
                            confianca=conf)
        else:
            bpm, bpm_info = 120.0, dict(
                fonte='padrão 120 (estimativa falhou; use --bpm)',
                confianca=0.0)
    trilhas = []
    detalhes = {}
    vocal_path = stems.get('vocals')
    with tempfile.TemporaryDirectory(prefix='mid2md-stems-bp-') as tmp:
        for stem in ('vocals', 'bass', 'other', 'guitar', 'piano'):
            caminho = stems.get(stem)
            if not caminho:
                continue
            canal, programa, nome = _STEM_MAPA[stem]
            mid = _rodar_basic_pitch(
                caminho, os.path.join(tmp, 'bp-' + stem))
            midi_stem = parse_midi(mid)
            notas = [(_tick_para_seg(midi_stem, n['start_tick']),
                      _tick_para_seg(midi_stem, n['end_tick']),
                      n['pitch'], n['velocity'])
                     for n in midi_stem['notes']]
            brutas = len(notas)
            notas, removidas = _filtrar_notas_papel(notas, stem)
            detalhes[stem] = dict(notas_brutas=brutas,
                                  notas_usadas=len(notas),
                                  removidas_filtro_papel=removidas)
            if notas:
                trilhas.append(dict(nome=nome, canal=canal,
                                    programa=programa, notas=notas))
        bateria_info = None
        if stems.get('drums'):
            notas_bat, bateria_info = _detectar_bateria_stem(
                stems['drums'], ffmpeg)
            detalhes['drums'] = bateria_info
            if notas_bat:
                canal, programa, nome = _STEM_MAPA['drums']
                trilhas.append(dict(nome=nome, canal=canal,
                                    programa=programa,
                                    notas=notas_bat))
    if not trilhas:
        raise ErroUso('nenhum stem transcritível foi gerado')
    # harmonia não dobra melodia/baixo nota a nota (mesmo onset+pitch)
    ocupadas = set()
    for t in trilhas:
        if t['canal'] in (0, 2):
            for ini, _fim, pitch, _vel in t['notas']:
                ocupadas.add((round(ini, 2), pitch))
    for t in trilhas:
        if t['canal'] in (1, 3, 4):
            antes = len(t['notas'])
            t['notas'] = [n for n in t['notas']
                          if (round(n[0], 2), n[2]) not in ocupadas]
            if antes != len(t['notas']):
                detalhes.setdefault('harmonia_dedupe', {})[
                    t['nome']] = antes - len(t['notas'])
    trilhas = [t for t in trilhas if t['notas']]
    _escrever_midi_junto(trilhas, destino, bpm=bpm)
    midi = parse_midi(destino)
    return destino, dict(
        tipo='audio_transcrito_com_stems',
        arquivo=os.path.basename(entrada),
        transcritor='Demucs (stems) + Basic Pitch por papel + '
                    'bateria detectada do stem',
        separar=True, padrao_automatico=padrao_automatico,
        separacao=sep_info, bpm_usado=round(bpm, 2),
        bpm_info=bpm_info,
        transcrito='transcrito.mid',
        notas_transcritas=len(midi['notes']),
        stems=[t['nome'] for t in trilhas],
        detalhes_por_stem=detalhes,
        stem_vocal=vocal_path,
        aviso='transcrição automática é rascunho: confira e corrija '
              'o transcrito.mid (stems melhoram muito o papel de '
              'cada instrumento e a bateria entra, mas nota '
              'fantasma e erro de oitava ainda acontecem; nunca '
              '1:1)')


# ---------------------------------------------------------------------
# 9. Múltiplos MIDIs da mesma música: seleção por pontuação
# ---------------------------------------------------------------------
# Determinístico (não é IA): classifica as trilhas de todas as
# fontes, pontua cada candidata e monta um MIDI fundido com a melhor
# trilha de melodia/baixo/contramelodia/rítmica (fonte única nessas
# funções, p/ não quebrar o fraseado), harmonia unida com dedupe e
# bateria unida com dedupe. Com MP3 guia, a pontuação ganha
# correlação de onsets com a dinâmica do guia + compatibilidade de
# registro com o brilho. Tudo registrado em fontes.json.


def _histograma_pc(notas):
    hist = [0.0] * 12
    for n in notas:
        hist[n['pitch'] % 12] += 1
    total = sum(hist) or 1.0
    return [h / total for h in hist]


def _correlacao(xs, ys):
    n = min(len(xs), len(ys))
    if n < 3:
        return 0.0
    xs, ys = xs[:n], ys[:n]
    mx, my = sum(xs) / n, sum(ys) / n
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    den = math.sqrt(sum((x - mx) ** 2 for x in xs)
                    * sum((y - my) ** 2 for y in ys))
    return num / den if den > 0 else 0.0


def _alinhar_fonte(midi_fonte, ref_hist, ref_primeiro_step):
    """Offset inicial + transposição detectados de uma fonte.

    Devolve (offset_steps, transposicao_semitons, confianca)."""
    notas = midi_fonte['notes']
    primeiro = min((n['start_step'] for n in notas), default=0)
    offset = primeiro - ref_primeiro_step
    melodicas = [n for n in notas if n['channel'] != 9]
    hist = _histograma_pc(melodicas)
    melhor = (0, -2.0)
    for shift in range(12):
        rot = [hist[(i + shift) % 12] for i in range(12)]
        corr = _correlacao(ref_hist, rot)
        if corr > melhor[1]:
            melhor = (shift, corr)
    shift, corr = melhor
    # hist rotacionado por shift casa com a referência => a fonte
    # está shift semitons acima; transpor -shift (forma curta)
    transposicao = -shift if shift <= 6 else 12 - shift
    return offset, transposicao, round(corr, 3)


def selecionar_fontes(caminhos, guia=None, bpm_override=None):
    """Funde vários MIDIs da mesma música escolhendo por função.

    Devolve (midi_fundido, infos, fontes_info)."""
    fontes = []
    for caminho in caminhos:
        midi = parse_midi(caminho)
        infos = analisar_canais(midi)
        quantizar(midi)
        fontes.append(dict(caminho=caminho,
                           arquivo=os.path.join(
                               os.path.basename(os.path.dirname(
                                   os.path.abspath(caminho))),
                               os.path.basename(caminho)),
                           midi=midi, infos=infos))
    ref = fontes[0]
    bpm = bpm_override or ref['midi']['bpm']
    ref_notas = ref['midi']['notes']
    ref_primeiro = min((n['start_step'] for n in ref_notas), default=0)
    ref_hist = _histograma_pc(
        [n for n in ref_notas if n['channel'] != 9])
    ref_total_steps = max((n['end_step'] for n in ref_notas),
                          default=64)
    # alinhamento de cada fonte à referência
    for i, fonte in enumerate(fontes):
        if i == 0:
            fonte.update(offset=0, transposicao=0, confianca=1.0)
        else:
            offset, transp, conf = _alinhar_fonte(
                fonte['midi'], ref_hist, ref_primeiro)
            fonte.update(offset=offset, transposicao=transp,
                         confianca=conf)
        fonte['confiavel'] = fonte['confianca'] >= 0.5
        for n in fonte['midi']['notes']:
            n['step_alinhado'] = n['start_step'] - fonte['offset']
            n['end_alinhado'] = n['end_step'] - fonte['offset']
            n['pitch_alinhado'] = n['pitch'] + (
                0 if fonte['infos'][n['channel']]['bateria']
                else fonte['transposicao'])
    # consenso: nota (passo, pitch) presente em 2+ fontes
    presenca = defaultdict(set)
    for i, fonte in enumerate(fontes):
        for n in fonte['midi']['notes']:
            if not fonte['infos'][n['channel']]['bateria']:
                presenca[(n['step_alinhado'],
                          n['pitch_alinhado'])].add(i)
    # envelope do guia por compasso (RMS) p/ correlação de onsets
    guia_rms = []
    steps_compasso = 16
    if guia:
        guia_rms = [10 ** (c['rms_dbfs'] / 20.0)
                    if c['rms_dbfs'] is not None else 0.0
                    for c in guia['compassos']]
        num, den = ref['midi']['time_sig']
        steps_compasso = max(1, int(round(num * 4.0 / den * 4)))
    candidatos = []
    for i, fonte in enumerate(fontes):
        for ch, info in sorted(fonte['infos'].items()):
            notas = [n for n in fonte['midi']['notes']
                     if n['channel'] == ch]
            if not notas:
                continue
            cobertos = set()
            for n in notas:
                cobertos.update(range(max(0, n['step_alinhado']),
                                      max(0, n['end_alinhado'])))
            completude = min(1.0, len(cobertos)
                             / max(1, ref_total_steps))
            if info['bateria']:
                consenso = 0.0
            else:
                consenso = (sum(1 for n in notas
                                if len(presenca[(n['step_alinhado'],
                                                 n['pitch_alinhado'])])
                                >= 2) / len(notas))
            dens = info['densidade_notas_por_beat']
            dens_saudavel = 1.0 if 0.1 <= dens <= 6 else (
                0.4 if dens > 6 else 0.6)
            base_funcao = (info['score_baixo']
                           if info['funcao'] == 'baixo'
                           else info['notabilidade'])
            pontuacao = (0.35 * min(1.0, base_funcao)
                         + 0.20 * completude
                         + 0.15 * consenso
                         + 0.15 * dens_saudavel
                         + 0.15 * info['velocity_media'] / 127.0)
            detalhe = dict(notabilidade=info['notabilidade'],
                           score_baixo=info['score_baixo'],
                           completude=round(completude, 3),
                           consenso=round(consenso, 3),
                           densidade_saudavel=dens_saudavel,
                           velocity_media=info['velocity_media'])
            if guia and not info['bateria']:
                onsets = [0] * len(guia_rms)
                for n in notas:
                    comp = n['step_alinhado'] // steps_compasso
                    if 0 <= comp < len(onsets):
                        onsets[comp] += 1
                corr = _correlacao([float(o) for o in onsets],
                                   guia_rms)
                freq_registro = 440.0 * 2 ** (
                    (info['pitch_medio'] - 69) / 12.0)
                centroide = guia['centroide_medio_hz'] or 0
                if centroide > 0 and freq_registro > 0:
                    # brilho típico fica ~2 oitavas acima do registro
                    erro_oita = abs(math.log2(
                        centroide / (freq_registro * 4)))
                    registro = max(0.0, 1.0 - erro_oita / 2.0)
                else:
                    registro = 0.5
                guia_score = 0.6 * (corr + 1) / 2 + 0.4 * registro
                detalhe['guia_correlacao_onsets'] = round(corr, 3)
                detalhe['guia_registro'] = round(registro, 3)
                detalhe['guia_score'] = round(guia_score, 3)
                pontuacao = 0.7 * pontuacao + 0.3 * guia_score
            candidatos.append(dict(
                fonte=i, arquivo=fonte['arquivo'], canal=ch,
                funcao=info['funcao'], familia=info['familia'],
                notas=len(notas), info=info, notas_lista=notas,
                pontuacao=round(pontuacao, 4), detalhe=detalhe,
                confiavel=fonte['confiavel']))
    # ---- seleção por função ----
    escolhidos = []   # (candidato, papel)
    selecao = {}

    def melhor(funcao):
        cands = [c for c in candidatos if c['funcao'] == funcao]
        return max(cands, key=lambda c: c['pontuacao']) if cands \
            else None

    for funcao in ('melodia', 'baixo', 'contramelodia', 'ritmica'):
        vencedor = melhor(funcao)
        if vencedor:
            escolhidos.append((vencedor, funcao))
            selecao[funcao] = dict(
                arquivo=vencedor['arquivo'],
                canal=vencedor['canal'] + 1,
                pontuacao=vencedor['pontuacao'],
                motivo='maior pontuação entre %d candidata(s) de %s'
                       % (len([c for c in candidatos
                               if c['funcao'] == funcao]), funcao))
    # harmonia/arpejo: une complementares com dedupe exato
    harm = [c for c in candidatos
            if c['funcao'] in ('harmonia', 'arpejo')
            and c['pontuacao'] >= 0.30
            and (c['confiavel'] or c['fonte'] == 0)]
    harm.sort(key=lambda c: -c['pontuacao'])
    harm = harm[:6]
    # Regra de produto: mistura cega nunca é padrão. Sem MP3 guia,
    # harmonia de outra fonte só une com prova de compatibilidade
    # harmônica contra a referência (tom/grade já alinhados e
    # choque em tempo forte não pode piorar > 2 pontos).
    ref_funcao = [dict(n, funcao=ref['infos'][n['channel']]['funcao'])
                  for n in ref['midi']['notes']
                  if not ref['infos'][n['channel']]['bateria']]
    for n in ref_funcao:
        n['start_step'] = n.get('step_alinhado', n['start_step'])
        n['end_step'] = n.get('end_alinhado', n['end_step'])
        n['pitch'] = n.get('pitch_alinhado', n['pitch'])
    diss_ref = _auditoria_dissonancia(ref_funcao)
    choque_ref = diss_ref.get('harmonia_choque_pct') or 0
    harm_provada, harm_rejeitada = [], []
    for c in harm:
        if c['fonte'] == 0:
            harm_provada.append(c)
            continue
        cand = [dict(n, pitch=n['pitch_alinhado'],
                     start_step=n['step_alinhado'],
                     end_step=n['end_alinhado'], funcao=c['funcao'])
                for n in c['notas_lista'] if n['step_alinhado'] >= 0]
        diss = _auditoria_dissonancia(ref_funcao + cand)
        choque = diss.get('harmonia_choque_pct') or 0
        if choque > choque_ref + 2.0:
            harm_rejeitada.append(dict(
                arquivo=c['arquivo'], canal=c['canal'] + 1,
                funcao=c['funcao'], pontuacao=c['pontuacao'],
                motivo='sem prova harmônica: choque em tempo '
                       'forte %.1f%% -> %.1f%% contra a referência'
                       % (choque_ref, choque)))
        else:
            c['detalhe']['prova_harmonica_choque_pct'] = choque
            harm_provada.append(c)
    harm = harm_provada
    for c in harm:
        escolhidos.append((c, c['funcao']))
    selecao['harmonia_unida'] = [
        dict(arquivo=c['arquivo'], canal=c['canal'] + 1,
             funcao=c['funcao'], pontuacao=c['pontuacao'])
        for c in harm]
    selecao['harmonia_rejeitada'] = harm_rejeitada
    baterias = [c for c in candidatos if c['funcao'] == 'bateria']
    for c in baterias:
        escolhidos.append((c, 'bateria'))
    selecao['bateria_unida'] = [
        dict(arquivo=c['arquivo'], canal=c['canal'] + 1,
             pontuacao=c['pontuacao']) for c in baterias]
    # ---- monta o MIDI fundido (canais virtuais) ----
    ppq = 480
    notas_fundidas = []
    infos = {}
    vistos_harm = set()
    vistos_bat = set()
    canal_virtual = 0
    ordem = {'melodia': 0, 'contramelodia': 1, 'harmonia': 2,
             'arpejo': 3, 'ritmica': 4, 'baixo': 5, 'bateria': 6}
    escolhidos.sort(key=lambda cp: (ordem[cp[1]],
                                    -cp[0]['pontuacao']))
    for cand, papel in escolhidos:
        if papel == 'bateria':
            canal_v = 9
        else:
            canal_v = canal_virtual
            canal_virtual += 1
            if canal_virtual == 9:
                canal_virtual = 10
        if canal_v not in infos:
            info = dict(cand['info'])
            info.update(canal=canal_v, funcao=papel,
                        nome='%s:ch%d %s' % (cand['arquivo'],
                                             cand['canal'] + 1,
                                             cand['familia']),
                        motivo='selecionada de %s (pontuação %.3f)'
                               % (cand['arquivo'],
                                  cand['pontuacao']))
            infos[canal_v] = info
        for n in cand['notas_lista']:
            ini = n['step_alinhado']
            fim = max(ini + 1, n['end_alinhado'])
            if ini < 0:
                continue
            chave = (ini, n['pitch_alinhado'])
            if papel in ('harmonia', 'arpejo'):
                if chave in vistos_harm:
                    continue
                vistos_harm.add(chave)
            if papel == 'bateria':
                if chave in vistos_bat:
                    continue
                vistos_bat.add(chave)
            nova = dict(n)
            nova.update(channel=canal_v, pitch=n['pitch_alinhado'],
                        start_tick=ini * (ppq // 4),
                        end_tick=fim * (ppq // 4), track=canal_v)
            notas_fundidas.append(nova)
    # contagens reais por canal virtual
    for canal_v, info in infos.items():
        info['notas'] = sum(1 for n in notas_fundidas
                            if n['channel'] == canal_v)
    max_tick = max((n['end_tick'] for n in notas_fundidas), default=0)
    us = 60e6 / bpm
    fundido = dict(
        format=1, ppq=ppq, notes=notas_fundidas, max_tick=max_tick,
        tempo_events=[(0, us)], dominant_us=us, bpm=bpm,
        duration_sec=max_tick / ppq * us / 1e6,
        time_sig=ref['midi']['time_sig'],
        time_sigs=ref['midi']['time_sigs'],
        track_names={c: infos[c]['nome'] for c in infos},
        track_channels={c: {c} for c in infos},
        pitch_bend_count={0: sum(
            sum(f['midi']['pitch_bend_count'].values())
            for f in fontes)},
        pitch_bend_range=ref['midi']['pitch_bend_range'],
        pan_values={c: [64] for c in infos},
        mod_count={},
        sysex_count=sum(f['midi']['sysex_count'] for f in fontes),
        sustain_held=sum(f['midi']['sustain_held'] for f in fontes))
    fontes_info = dict(
        metodo='seleção por pontuação determinística (não é IA; '
               'IA só na transcrição MP3/Basic Pitch, quando usada)',
        bpm_referencia=round(bpm, 2),
        fontes=[dict(arquivo=f['arquivo'],
                     bpm_original=round(f['midi']['bpm'], 2),
                     duracao_seg=round(f['midi']['duration_sec'], 2),
                     notas=len(f['midi']['notes']),
                     offset_passos=f['offset'],
                     transposicao_semitons=f['transposicao'],
                     confianca_alinhamento=f['confianca'],
                     confiavel=f['confiavel'])
                for f in fontes],
        candidatos=[dict(arquivo=c['arquivo'], canal=c['canal'] + 1,
                         funcao=c['funcao'], familia=c['familia'],
                         notas=c['notas'],
                         pontuacao=c['pontuacao'],
                         detalhe=c['detalhe'])
                    for c in sorted(candidatos,
                                    key=lambda c: -c['pontuacao'])],
        selecao=selecao,
        com_guia_mp3=bool(guia),
        limites=[
            'melodia/baixo/contramelodia/rítmica vêm de uma fonte '
            'só (fraseado intacto); harmonia e bateria são unidas '
            'com dedupe exato',
            'fontes com andamento/estrutura muito diferentes '
            'alinham mal: confira offset/confiança e a duração de '
            'cada fonte',
            'guia MP3 ajuda a escolher (onsets/registro), não '
            'garante timbre 1:1',
        ])
    return fundido, infos, fontes_info


# ---------------------------------------------------------------------
# 10. Modo estrito ao MP3 (--estrito-mp3)
# ---------------------------------------------------------------------
# Feedback de ouvido real: unir harmonia de
# vários MIDIs sem prova de compatibilidade gerou melodia que não
# encaixava com acordes/baixo. O modo estrito mede cada fonte contra
# o MP3 (croma + onsets, busca de offset/transposição/escala de
# tempo), usa UMA fonte principal p/ melodia+baixo+harmonia, só
# aceita outra fonte p/ função que falta na principal e com prova
# harmônica, e filtra nota de harmonia que choca em tempo forte.
# Melodia e baixo nunca são alterados pelo filtro.

_NOMES_PC = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A',
             'A#', 'B']
# perfis de Krumhansl-Schmuckler (maior/menor)
_PERFIL_MAIOR = [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19,
                 2.39, 3.66, 2.29, 2.88]
_PERFIL_MENOR = [6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75,
                 3.98, 2.69, 3.34, 3.17]
_QUADRO_SEG = 0.5  # resolução do croma (guia e MIDI)


def _tom_estimado(midi, infos):
    hist = [0.0] * 12
    for n in midi['notes']:
        if infos[n['channel']]['bateria']:
            continue
        hist[n['pitch'] % 12] += ((n['end_tick'] - n['start_tick'])
                                  * n['velocity'])
    melhor = (None, -2.0)
    for modo, perfil in (('maior', _PERFIL_MAIOR),
                         ('menor', _PERFIL_MENOR)):
        for raiz in range(12):
            rot = [hist[(raiz + i) % 12] for i in range(12)]
            corr = _correlacao(perfil, rot)
            if corr > melhor[1]:
                melhor = ('%s %s' % (_NOMES_PC[raiz], modo), corr)
    return dict(tom=melhor[0], confianca=round(melhor[1], 3))


def _normalizar12(v):
    norma = math.sqrt(sum(x * x for x in v))
    return [x / norma for x in v] if norma > 0 else [0.0] * 12


def _chroma_guia(path, ffmpeg=None):
    """Croma + envelope de onsets do MP3 guia, quadros de 0,5 s."""
    amostras, sr, metodo = _decodificar_guia(path, ffmpeg)
    if not amostras:
        raise ErroUso('guia de áudio vazio ou ilegível: %s' % path)
    janela = 2048
    salto = max(1, int(sr * _QUADRO_SEG))
    hann = [0.5 - 0.5 * math.cos(2 * math.pi * i / (janela - 1))
            for i in range(janela)]
    # bin da FFT -> classe de pitch (55 Hz..4 kHz)
    pc_do_bin = []
    for k in range(janela // 2 + 1):
        freq = k * sr / janela
        if 55.0 <= freq <= 4000.0:
            pc_do_bin.append(int(round(
                69 + 12 * math.log2(freq / 440.0))) % 12)
        else:
            pc_do_bin.append(-1)
    chroma, onsets = [], []
    mags_ant = None
    for inicio in range(0, len(amostras), salto):
        trecho = [(amostras[inicio + i] if inicio + i < len(amostras)
                   else 0.0) * hann[i] for i in range(janela)]
        mags = _fft_magnitudes(trecho)
        croma = [0.0] * 12
        for k, m in enumerate(mags):
            pc = pc_do_bin[k]
            if pc >= 0:
                croma[pc] += m
        chroma.append(_normalizar12(croma))
        if mags_ant is None:
            onsets.append(0.0)
        else:
            fluxo = sum(max(0.0, m - a)
                        for m, a in zip(mags, mags_ant))
            onsets.append(fluxo / (sum(mags) + 1e-9))
        mags_ant = mags
    return dict(chroma=chroma, onsets=onsets,
                duracao_seg=len(amostras) / sr, metodo=metodo)


def _chroma_midi(midi, infos):
    """Croma + onsets do MIDI em quadros de 0,5 s (tempo real)."""
    dur = max(_QUADRO_SEG, midi['duration_sec'])
    n_quadros = int(math.ceil(dur / _QUADRO_SEG))
    chroma = [[0.0] * 12 for _ in range(n_quadros)]
    onsets = [0.0] * n_quadros
    for n in midi['notes']:
        if infos[n['channel']]['bateria']:
            continue
        ini = _tick_para_seg(midi, n['start_tick'])
        fim = max(ini + 0.05, _tick_para_seg(midi, n['end_tick']))
        q = int(ini / _QUADRO_SEG)
        if 0 <= q < n_quadros:
            onsets[q] += n['velocity'] / 127.0
        peso = n['velocity'] / 127.0
        for q in range(max(0, int(ini / _QUADRO_SEG)),
                       min(n_quadros,
                           int(math.ceil(fim / _QUADRO_SEG)))):
            sobre = (min(fim, (q + 1) * _QUADRO_SEG)
                     - max(ini, q * _QUADRO_SEG))
            if sobre > 0:
                chroma[q][n['pitch'] % 12] += peso * sobre
    return ([_normalizar12(c) for c in chroma], onsets)


def _score_croma(chroma_guia, chroma_midi, offset, transp, escala):
    """Coseno médio do croma: t_guia = t_midi*escala + offset."""
    soma = cont = 0
    for i, cg in enumerate(chroma_guia):
        if not any(cg):
            continue
        j = int(((i * _QUADRO_SEG - offset) / escala) / _QUADRO_SEG)
        if not (0 <= j < len(chroma_midi)):
            continue
        cm = chroma_midi[j]
        if not any(cm):
            continue
        soma += sum(cg[pc] * cm[(pc - transp) % 12]
                    for pc in range(12))
        cont += 1
    return (soma / cont if cont else 0.0), cont


def _classificar_pc(pc, raiz, tercas):
    """'acorde' | 'tensao' | 'choque' p/ uma classe de pitch."""
    intervalo = (pc - raiz) % 12
    if intervalo in (1, 6, 8):
        return 'choque'  # semitom/trítono contra fundamental/quinta
    for t in tercas:
        if (pc - t) % 12 in (1, 6, 11):
            return 'choque'  # semitom/trítono contra a terça
    if intervalo in (0, 3, 4, 7, 10, 11):
        return 'acorde'
    return 'tensao'  # 9ª (2), 11ª (5), 6ª/13ª (9)


def _auditoria_dissonancia(notas):
    """Encaixe melodia/harmonia x acorde em tempos fortes.

    notas: dicts com pitch, start_step, end_step, funcao. Conta
    nota-tempo (nota ativa em cada beat forte)."""
    if not notas:
        return dict(tempos_fortes=0)
    max_step = max(n['end_step'] for n in notas)
    por_funcao = defaultdict(list)
    for n in notas:
        por_funcao[n['funcao']].append(n)

    def ativas(funcoes, passo):
        return [n for f in funcoes for n in por_funcao.get(f, [])
                if n['start_step'] <= passo < n['end_step']]

    cont = Counter()
    tempos = 0
    for passo in range(0, max_step, 4):
        baixo = ativas(('baixo',), passo)
        todas = ativas(('melodia', 'baixo', 'harmonia',
                        'contramelodia', 'ritmica', 'arpejo'), passo)
        if not todas:
            continue
        if baixo:
            raiz = min(baixo, key=lambda n: n['pitch'])['pitch'] % 12
        else:
            raiz = min(todas, key=lambda n: n['pitch'])['pitch'] % 12
        pcs = {n['pitch'] % 12 for n in todas}
        tercas = [t for t in ((raiz + 3) % 12, (raiz + 4) % 12)
                  if t in pcs]
        tempos += 1
        for grupo, funcoes in (
                ('melodia', ('melodia',)),
                ('harmonia', ('harmonia', 'contramelodia',
                              'ritmica', 'arpejo'))):
            for n in ativas(funcoes, passo):
                classe = _classificar_pc(n['pitch'] % 12, raiz,
                                         tercas)
                cont['%s_%s' % (grupo, classe)] += 1
                cont['%s_total' % grupo] += 1

    def pct(grupo, classe):
        total = cont['%s_total' % grupo]
        return (round(100.0 * cont['%s_%s' % (grupo, classe)]
                      / total, 1) if total else None)

    return dict(
        tempos_fortes=tempos,
        melodia_total=cont['melodia_total'],
        melodia_nota_do_acorde_pct=pct('melodia', 'acorde'),
        melodia_tensao_aceitavel_pct=pct('melodia', 'tensao'),
        melodia_choque_pct=pct('melodia', 'choque'),
        harmonia_total=cont['harmonia_total'],
        harmonia_nota_do_acorde_pct=pct('harmonia', 'acorde'),
        harmonia_tensao_aceitavel_pct=pct('harmonia', 'tensao'),
        harmonia_fora_do_acorde_pct=(
            round(100.0 - pct('harmonia', 'acorde'), 1)
            if cont['harmonia_total'] else None),
        harmonia_choque_pct=pct('harmonia', 'choque'),
        definicao='tempo forte = cada beat; choque = semitom ou '
                  'trítono contra fundamental/terça (ou b6 contra '
                  'a quinta); tensão aceitável = 9/11/13; acorde '
                  '= fundamental/terça/quinta/sétima')


def _filtro_harmonico(colocadas):
    """Remove/move nota de harmonia que choca em tempo forte.

    Melodia e baixo nunca são alterados. Devolve (colocadas, info)."""
    por_funcao = defaultdict(list)
    for c in colocadas:
        por_funcao[c['funcao']].append(c)

    def ativas(funcoes, passo):
        return [c for f in funcoes for c in por_funcao.get(f, [])
                if c['start_step'] <= passo < c['end_step']]

    movidas = removidas = avaliadas = 0
    for c in colocadas:
        if c['funcao'] not in ('harmonia', 'contramelodia',
                               'ritmica', 'arpejo'):
            continue
        if c['start_step'] % 4 != 0:
            continue
        baixo = ativas(('baixo',), c['start_step'])
        if not baixo:
            continue  # sem fundamental provada: não mexe
        raiz = min(baixo, key=lambda n: n['pitch'])['pitch'] % 12
        pcs = {n['pitch'] % 12 for n in ativas(
            ('melodia', 'baixo', 'harmonia', 'contramelodia'),
            c['start_step'])}
        tercas = [t for t in ((raiz + 3) % 12, (raiz + 4) % 12)
                  if t in pcs]
        avaliadas += 1
        if _classificar_pc(c['pitch'] % 12, raiz, tercas) != 'choque':
            continue
        alvos = {raiz, (raiz + 7) % 12, (raiz + 10) % 12,
                 (raiz + 11) % 12} | set(tercas)
        delta = None
        for d in (1, -1, 2, -2):
            if (c['pitch'] + d) % 12 in alvos:
                delta = d
                break
        if delta is None:
            c['removida_estrito'] = True
            removidas += 1
        else:
            c['pitch'] += delta
            c['pitch_out'] = max(12, min(108,
                                         c['pitch_out'] + delta))
            movidas += 1
    restantes = [c for c in colocadas
                 if not c.get('removida_estrito')]
    return restantes, dict(
        notas_harmonia_avaliadas=avaliadas, movidas=movidas,
        removidas=removidas,
        regra='só harmonia/contramelodia/rítmica/arpejo em tempo '
              'forte, com baixo presente; move p/ nota do acorde '
              'mais próxima (±2 semitons) ou remove; melodia e '
              'baixo intocados')


def _diagnosticar_fonte(caminho, guia_croma):
    midi = parse_midi(caminho)
    infos = analisar_canais(midi)
    quantizar(midi)
    chroma_m, onsets_m = _chroma_midi(midi, infos)
    chroma_g, onsets_g = guia_croma['chroma'], guia_croma['onsets']
    dur_g, dur_m = guia_croma['duracao_seg'], midi['duration_sec']
    razao = dur_g / dur_m if dur_m > 0 else 1.0
    escalas = sorted({1.0, round(razao, 4)})
    melhor = None  # (score, offset, transp, escala, quadros)
    for escala in escalas:
        for transp in range(-6, 7):
            for off2 in range(-20, 21):
                offset = off2 * 0.5
                score, cont = _score_croma(chroma_g, chroma_m,
                                           offset, transp, escala)
                if cont < 20:
                    continue
                if melhor is None or score > melhor[0]:
                    melhor = (score, offset, transp, escala, cont)
    # refina a escala em volta do melhor (time-warp suave)
    if melhor:
        _, offset, transp, escala0, _ = melhor
        for fator in (0.96, 0.98, 0.99, 1.01, 1.02, 1.04):
            escala = escala0 * fator
            score, cont = _score_croma(chroma_g, chroma_m, offset,
                                       transp, escala)
            if score > melhor[0]:
                melhor = (score, offset, transp, escala, cont)
    score, offset, transp, escala, cont = melhor or (0, 0, 0, 1, 0)
    # ganhos p/ decidir aplicar transposição/escala
    score_sem_transp, _ = _score_croma(chroma_g, chroma_m, offset,
                                       0, escala)
    score_sem_escala, _ = _score_croma(chroma_g, chroma_m, offset,
                                       transp, 1.0)
    score_base, _ = _score_croma(chroma_g, chroma_m, 0.0, 0, 1.0)
    # correlação de onsets no melhor alinhamento
    env_g, env_m = [], []
    for i, v in enumerate(onsets_g):
        j = int(((i * _QUADRO_SEG - offset) / escala) / _QUADRO_SEG)
        if 0 <= j < len(onsets_m):
            env_g.append(v)
            env_m.append(onsets_m[j])
    corr_onsets = _correlacao(env_g, env_m)
    notas_funcao = [dict(n, funcao=infos[n['channel']]['funcao'])
                    for n in midi['notes']
                    if not infos[n['channel']]['bateria']]
    diag = dict(
        arquivo=os.path.join(
            os.path.basename(os.path.dirname(
                os.path.abspath(caminho))),
            os.path.basename(caminho)),
        duracao_seg=round(dur_m, 2), bpm=round(midi['bpm'], 2),
        compasso='%d/%d' % midi['time_sig'],
        notas=len(midi['notes']),
        tom_estimado=_tom_estimado(midi, infos),
        compatibilidade=dict(
            croma_melhor=round(score, 3),
            croma_sem_alinhamento=round(score_base, 3),
            offset_seg=offset, transposicao_semitons=transp,
            escala_tempo=round(escala, 4),
            ganho_transposicao=round(score - score_sem_transp, 3),
            ganho_escala=round(score - score_sem_escala, 3),
            quadros_comparados=cont,
            correlacao_onsets=round(corr_onsets, 3),
            indice=round(0.75 * score
                         + 0.25 * max(0.0, corr_onsets), 3)),
        dissonancia_interna=_auditoria_dissonancia(notas_funcao),
        funcoes={str(ch): infos[ch]['funcao'] for ch in sorted(infos)})
    return dict(caminho=caminho, midi=midi, infos=infos, diag=diag)


def selecionar_estrito(caminhos, guia_path, ffmpeg=None,
                       bpm_override=None):
    """Modo estrito: fonte principal única provada contra o MP3.

    Devolve (midi, infos, fontes_info)."""
    guia_croma = _chroma_guia(guia_path, ffmpeg=ffmpeg)
    fontes = [_diagnosticar_fonte(c, guia_croma) for c in caminhos]
    fontes.sort(key=lambda f: -f['diag']['compatibilidade']['indice'])
    principal = fontes[0]
    comp = principal['diag']['compatibilidade']
    # decisões de alinhamento (só aplica com ganho provado)
    transp = (comp['transposicao_semitons']
              if comp['ganho_transposicao'] >= 0.02 else 0)
    escala = (comp['escala_tempo']
              if abs(comp['escala_tempo'] - 1.0) >= 0.015
              and comp['ganho_escala'] >= 0.01 else 1.0)
    offset = comp['offset_seg'] if abs(comp['offset_seg']) >= 1.0 \
        else 0.0
    midi = principal['midi']
    bpm = bpm_override or midi['bpm'] / escala
    ppq = midi['ppq']
    offset_ticks = int(round(offset * bpm / 60.0 * ppq))
    notas = []
    descartadas_offset = 0
    for n in midi['notes']:
        nova = dict(n)
        if not principal['infos'][n['channel']]['bateria']:
            nova['pitch'] = max(0, min(127, n['pitch'] + transp))
        nova['start_tick'] = n['start_tick'] + offset_ticks
        nova['end_tick'] = n['end_tick'] + offset_ticks
        if nova['end_tick'] <= 0:
            descartadas_offset += 1
            continue
        nova['start_tick'] = max(0, nova['start_tick'])
        notas.append(nova)
    midi = dict(midi)
    midi.update(notes=notas, bpm=bpm, dominant_us=60e6 / bpm,
                duration_sec=(midi['duration_sec'] * escala
                              + offset),
                max_tick=max((n['end_tick'] for n in notas),
                             default=0))
    infos = analisar_canais(midi)
    funcoes_presentes = {i['funcao'] for i in infos.values()}
    # outras fontes: só função que falta, com prova harmônica
    aceitas, rejeitadas = [], []
    canal_livre = [c for c in range(16) if c not in infos and c != 9]
    for fonte in fontes[1:]:
        fcomp = fonte['diag']['compatibilidade']
        for ch, info in sorted(fonte['infos'].items()):
            funcao = info['funcao']
            if funcao in ('harmonia', 'arpejo'):
                rejeitadas.append(dict(
                    arquivo=fonte['diag']['arquivo'], canal=ch + 1,
                    funcao=funcao,
                    motivo='união de harmonia de outra fonte é '
                           'proibida no modo estrito'))
                continue
            if funcao in funcoes_presentes:
                rejeitadas.append(dict(
                    arquivo=fonte['diag']['arquivo'], canal=ch + 1,
                    funcao=funcao,
                    motivo='função já existe na fonte principal'))
                continue
            # prova: croma da fonte x MP3 + choque contra a principal
            prova_croma = fcomp['croma_melhor']
            cand = [n for n in fonte['midi']['notes']
                    if n['channel'] == ch]
            # tempos do candidato -> linha do tempo da principal
            f_escala = fcomp['escala_tempo']
            f_offset = fcomp['offset_seg']
            f_transp = fcomp['transposicao_semitons']
            convertidas = []
            for n in cand:
                t_ini = _tick_para_seg(fonte['midi'],
                                       n['start_tick'])
                t_fim = _tick_para_seg(fonte['midi'], n['end_tick'])
                g_ini = t_ini * f_escala + f_offset
                g_fim = t_fim * f_escala + f_offset
                p_ini = (g_ini - offset) / escala
                p_fim = (g_fim - offset) / escala
                if p_fim <= 0:
                    continue
                ini_step = int(round(max(0.0, p_ini) * bpm
                                     / 60.0 * 4))
                fim_step = max(ini_step + 1,
                               int(round(p_fim * bpm / 60.0 * 4)))
                convertidas.append(dict(
                    n, pitch=max(0, min(127, n['pitch'] + f_transp
                                        - transp)),
                    start_step=ini_step, end_step=fim_step,
                    funcao=funcao))
            principais = [dict(n, funcao=infos[n['channel']]['funcao'])
                          for n in notas
                          if not infos[n['channel']]['bateria']]
            # quantiza a principal p/ a auditoria de choque
            for n in principais:
                grid = ppq / 4.0
                n['start_step'] = int(round(n['start_tick'] / grid))
                n['end_step'] = max(n['start_step'] + 1,
                                    int(round(n['end_tick'] / grid)))
            diss = _auditoria_dissonancia(
                principais + [c for c in convertidas
                              if funcao != 'bateria'])
            diss_sem = _auditoria_dissonancia(principais)
            choque = diss.get('harmonia_choque_pct') or 0
            choque_sem = diss_sem.get('harmonia_choque_pct') or 0
            if prova_croma < 0.45 or choque > choque_sem + 2.0:
                rejeitadas.append(dict(
                    arquivo=fonte['diag']['arquivo'], canal=ch + 1,
                    funcao=funcao,
                    motivo='sem prova suficiente: croma %.3f, '
                           'choque %.1f%% -> %.1f%%'
                           % (prova_croma, choque_sem, choque)))
                continue
            if funcao == 'bateria':
                canal_v = 9
                if 9 in infos:
                    rejeitadas.append(dict(
                        arquivo=fonte['diag']['arquivo'],
                        canal=ch + 1, funcao=funcao,
                        motivo='principal já tem bateria'))
                    continue
            elif canal_livre:
                canal_v = canal_livre.pop(0)
            else:
                rejeitadas.append(dict(
                    arquivo=fonte['diag']['arquivo'], canal=ch + 1,
                    funcao=funcao, motivo='sem canal virtual livre'))
                continue
            novo_info = dict(info)
            novo_info.update(
                canal=canal_v, funcao=funcao,
                nome='%s:ch%d %s' % (fonte['diag']['arquivo'],
                                     ch + 1, info['familia']),
                motivo='aceita no modo estrito: função faltava, '
                       'croma %.3f, choque %.1f%% -> %.1f%%'
                       % (prova_croma, choque_sem, choque))
            infos[canal_v] = novo_info
            funcoes_presentes.add(funcao)
            for c in convertidas:
                nova = dict(c)
                nova.update(channel=canal_v, track=canal_v,
                            start_tick=c['start_step'] * (ppq // 4),
                            end_tick=c['end_step'] * (ppq // 4))
                notas.append(nova)
            aceitas.append(dict(
                arquivo=fonte['diag']['arquivo'], canal=ch + 1,
                funcao=funcao, croma=prova_croma,
                choque_antes_pct=choque_sem,
                choque_depois_pct=choque))
    midi['notes'] = sorted(notas, key=lambda n: (
        n['start_tick'], n['channel'], n['pitch']))
    midi['max_tick'] = max((n['end_tick'] for n in notas), default=0)
    for canal_v, info in infos.items():
        info['notas'] = sum(1 for n in notas
                            if n['channel'] == canal_v)
    fontes_info = dict(
        metodo='modo estrito ao MP3: fonte principal única '
               '(melodia+baixo+harmonia) escolhida por '
               'compatibilidade medida com o guia (croma+onsets); '
               'outra fonte só p/ função que falta e com prova '
               'harmônica; união de harmonia proibida',
        guia=dict(arquivo=os.path.basename(guia_path),
                  duracao_seg=round(guia_croma['duracao_seg'], 2)),
        diagnostico=[f['diag'] for f in fontes],
        fonte_principal=principal['diag']['arquivo'],
        alinhamento_aplicado=dict(
            offset_seg=offset, transposicao_semitons=transp,
            escala_tempo=round(escala, 4),
            bpm_resultante=round(bpm, 2),
            notas_descartadas_por_offset=descartadas_offset,
            regra='transposição só com ganho de croma >= 0,02; '
                  'escala (reescala global de BPM) só se divergir '
                  '>= 1,5% com ganho >= 0,01; offset só se '
                  '>= 1 s; sem warp por seção quando a estrutura '
                  'não prova alinhamento'),
        extras_aceitas=aceitas, extras_rejeitadas=rejeitadas,
        limites=[
            'croma de mix densa é medida aproximada de '
            'compatibilidade harmônica, não prova de arranjo '
            'idêntico',
            'se o MP3 for outra versão/arranjo, o modo estrito '
            'escolhe a fonte mais próxima e filtra choques, mas '
            'seguir à risca exige transcrever o MP3 e usar a '
            'transcrição como fonte principal',
        ])
    return midi, infos, fontes_info


# ---------------------------------------------------------------------
# 11. Refinamento contra o guia (ciclo guiado por medição)
# ---------------------------------------------------------------------
# Pedido de uso real, após aprovar a versão anterior:
# "aprimore e aperfeiçoe o MID2MD para gerar uma versão mais
# perfeita ao MP3 base". Refinamento é genérico (vale p/ qualquer
# música com guia no modo estrito, padrão ligado; --sem-refinar
# desliga) e cada passo é medido antes/depois:
#   1. estrutura: DTW de croma por compasso guia x fonte; trecho
#      do guia sem correspondente só vira repetição de seção do
#      MIDI com similaridade E dinâmica provadas — outro/aplauso
#      no fim não é inventado;
#   2. dinâmica por nota: loudness do guia no onset de
#      melodia/baixo + fator de compasso (intro suave, refrão
#      forte), suave e limitado;
#   3. bateria contra o guia: adiciona hit forte do guia que
#      falta, rebaixa hit em compasso onde o guia está sem
#      bateria e quieto (limiares conservadores);
#   4. timbre/brilho iterativo (DualPCM): renderiza, mede
#      centroide/bandas por compasso vs guia, ajusta TL de
#      moduladores/feedback/volumes e re-renderiza até 3x,
#      ficando com o melhor medido;
#   5. espaço: pan duro L/R da harmonia conforme imagem estéreo
#      do guia e pan MIDI da fonte; eco PSG curto na melodia se
#      a cauda do guia for reverberante.
# Honestidade: "mais perfeita" = mais perto MEDIDO em
# estrutura/dinâmica/bateria/brilho. Timbre FM continua
# aproximação e o vocal da gravação vira melodia FM, não voz.


def _correlacao(xs, ys):
    pares = [(x, y) for x, y in zip(xs, ys)
             if x is not None and y is not None]
    if len(pares) < 3:
        return None
    mx = sum(p[0] for p in pares) / len(pares)
    my = sum(p[1] for p in pares) / len(pares)
    num = sum((x - mx) * (y - my) for x, y in pares)
    den = math.sqrt(sum((x - mx) ** 2 for x, _ in pares)
                    * sum((y - my) ** 2 for _, y in pares))
    return round(num / den, 3) if den > 0 else None


def _ler_wav_canais(path):
    """WAV -> (lista de canais float, sample_rate)."""
    with wave.open(path, 'rb') as w:
        n, sr = w.getnframes(), w.getframerate()
        canais, largura = w.getnchannels(), w.getsampwidth()
        raw = w.readframes(n)
    if largura == 1:
        vals = [(b - 128) / 128.0 for b in raw]
    elif largura == 2:
        arr = array.array('h')
        arr.frombytes(raw[:len(raw) // 2 * 2])
        vals = [v / 32768.0 for v in arr]
    elif largura == 3:
        vals = []
        for i in range(0, len(raw) - 2, 3):
            v = raw[i] | (raw[i + 1] << 8) | (raw[i + 2] << 16)
            if v >= 0x800000:
                v -= 0x1000000
            vals.append(v / 8388608.0)
    elif largura == 4:
        arr = array.array('i')
        arr.frombytes(raw[:len(raw) // 4 * 4])
        vals = [v / 2147483648.0 for v in arr]
    else:
        raise ErroUso('wav com largura inesperada: %d bytes' % largura)
    return ([vals[c::canais] for c in range(canais)], sr)


def _decodificar_estereo(path, ffmpeg=None):
    """Guia -> (canal L, canal R, sr, método). Mono vira L=R."""
    if path.lower().endswith('.wav'):
        try:
            canais, sr = _ler_wav_canais(path)
            if len(canais) >= 2:
                return canais[0], canais[1], sr, 'wav estéreo direto'
            return canais[0], canais[0], sr, 'wav mono direto'
        except (wave.Error, EOFError):
            pass
    ffmpeg_bin = _achar_ferramenta('ffmpeg', ffmpeg, 'FFMPEG_BIN')
    if not ffmpeg_bin:
        raise ErroUso('refinamento estéreo precisa do ffmpeg p/ '
                      'decodificar o guia (ou guia em .wav).')
    import tempfile
    fd, tmp = tempfile.mkstemp(suffix='.wav', prefix='mid2md-st-')
    os.close(fd)
    try:
        _rodar([ffmpeg_bin, '-y', '-loglevel', 'error', '-i', path,
                '-ac', '2', '-ar', '22050', '-codec:a', 'pcm_s16le',
                tmp])
        canais, sr = _ler_wav_canais(tmp)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    if len(canais) < 2:
        canais = [canais[0], canais[0]]
    return canais[0], canais[1], sr, 'ffmpeg -> PCM estéreo 22050 Hz'


def _espectro_compassos(amostras, sr, seg_compasso, offset_seg=0.0,
                        n_compassos=None):
    """Por compasso: RMS, centroide e fração de energia por banda
    (grave <250 Hz, médio 250–4000, agudo >4000). O compasso 0
    começa em offset_seg (alinhamento guia x arranjo)."""
    dur = len(amostras) / sr
    if n_compassos is None:
        n_compassos = max(0, int((dur - offset_seg) / seg_compasso))
    janela = 2048
    hann = [0.5 - 0.5 * math.cos(2 * math.pi * i / (janela - 1))
            for i in range(janela)]
    acum = defaultdict(lambda: [0.0, 0.0, 0.0, 0.0, 0.0])
    # soma_mag, soma_mag*freq, energia grave/médio/agudo
    for inicio in range(0, max(1, len(amostras) - janela), 8192):
        comp = int(((inicio / sr) - offset_seg) / seg_compasso)
        if comp < 0 or comp >= n_compassos:
            continue
        trecho = [amostras[inicio + i] * hann[i]
                  for i in range(janela)]
        mags = _fft_magnitudes(trecho)
        ac = acum[comp]
        for k, m in enumerate(mags):
            freq = k * sr / janela
            ac[0] += m
            ac[1] += m * freq
            if freq < 250:
                ac[2] += m * m
            elif freq <= 4000:
                ac[3] += m * m
            else:
                ac[4] += m * m
    compassos = []
    for c in range(n_compassos):
        ini = int((offset_seg + c * seg_compasso) * sr)
        fim = min(len(amostras),
                  int((offset_seg + (c + 1) * seg_compasso) * sr))
        trecho = amostras[max(0, ini):fim]
        rms = (math.sqrt(sum(a * a for a in trecho) / len(trecho))
               if trecho else 0.0)
        ac = acum.get(c)
        energia = sum(ac[2:5]) if ac else 0.0
        compassos.append(dict(
            compasso=c + 1, rms=rms, rms_dbfs=_db(rms),
            centroide_hz=(round(ac[1] / ac[0])
                          if ac and ac[0] > 0 else None),
            banda_grave=(round(ac[2] / energia, 4)
                         if energia > 0 else None),
            banda_medio=(round(ac[3] / energia, 4)
                         if energia > 0 else None),
            banda_agudo=(round(ac[4] / energia, 4)
                         if energia > 0 else None)))
    return compassos


def _distancia_espectral(guia_bars, render_bars):
    """Distância espectral média por compasso (0 = igual):
    metade diferença de bandas, metade razão de centroide.
    Também devolve médias ponderadas e correlação de dinâmica."""
    pares = [(g, r) for g, r in zip(guia_bars, render_bars)
              if g['rms_dbfs'] is not None and g['rms_dbfs'] > -45
              and r['rms_dbfs'] is not None and r['rms_dbfs'] > -50
              and g['centroide_hz'] and r['centroide_hz']]
    if not pares:
        return dict(distancia=None, compassos=0)
    dists = []
    for g, r in pares:
        bandas = 0.5 * sum(abs((g[k] or 0) - (r[k] or 0)) for k in
                           ('banda_grave', 'banda_medio',
                            'banda_agudo'))
        cent = min(1.0, abs(math.log2(
            r['centroide_hz'] / g['centroide_hz'])))
        dists.append(0.5 * bandas + 0.5 * cent)

    def media(bars, chave):
        vals = [(b[chave], b['rms']) for b in bars
                if b[chave] is not None]
        peso = sum(p for _, p in vals)
        return (round(sum(v * p for v, p in vals) / peso, 4)
                if peso > 0 else None)

    gs = [g for g, _ in pares]
    rs = [r for _, r in pares]
    return dict(
        distancia=round(sum(dists) / len(dists), 4),
        compassos=len(pares),
        centroide_guia_hz=media(gs, 'centroide_hz'),
        centroide_render_hz=media(rs, 'centroide_hz'),
        bandas_guia={k: media(gs, 'banda_' + k)
                     for k in ('grave', 'medio', 'agudo')},
        bandas_render={k: media(rs, 'banda_' + k)
                       for k in ('grave', 'medio', 'agudo')},
        dinamica_correlacao=_correlacao(
            [g['rms_dbfs'] for g in gs], [r['rms_dbfs'] for r in rs]))


def _cos12(a, b):
    if not any(a) or not any(b):
        return 0.0
    return sum(x * y for x, y in zip(a, b))


def _chroma_compassos_fonte(colocadas, steps_compasso, n_compassos):
    chroma = [[0.0] * 12 for _ in range(n_compassos)]
    for c in colocadas:
        comp = c['start_step'] // steps_compasso
        if 0 <= comp < n_compassos:
            peso = (c['velocity'] / 127.0) * max(
                1, c['end_step'] - c['start_step'])
            chroma[comp][c['pitch_out'] % 12] += peso
    return [_normalizar12(c) for c in chroma]


def _chroma_compassos_guia(path, ffmpeg, seg_compasso, offset_seg,
                           n_compassos):
    dados = _chroma_guia(path, ffmpeg=ffmpeg)
    chroma = [[0.0] * 12 for _ in range(n_compassos)]
    for i, quadro in enumerate(dados['chroma']):
        comp = int(((i * _QUADRO_SEG) - offset_seg) / seg_compasso)
        if 0 <= comp < n_compassos:
            for pc in range(12):
                chroma[comp][pc] += quadro[pc]
    return [_normalizar12(c) for c in chroma]


def _dtw_compassos(guia_bars, fonte_bars):
    """DTW por compasso: diagonal = casa, guia-sozinho = trecho
    do guia sem correspondente na fonte, fonte-sozinha = trecho
    da fonte que o guia não tem. Banda limita o desvio."""
    n, m = len(guia_bars), len(fonte_bars)
    if not n or not m:
        return [], None
    banda = max(10, abs(n - m) + 6)
    INF = float('inf')
    custo = [[INF] * m for _ in range(n)]
    veio = [[None] * m for _ in range(n)]
    for i in range(n):
        for j in range(max(0, i - banda), min(m, i + banda + 1)):
            sim = _cos12(guia_bars[i], fonte_bars[j])
            opcoes = []
            if i == 0 and j == 0:
                opcoes.append((1.0 - sim, 'diag'))
            if i > 0 and j > 0 and custo[i - 1][j - 1] < INF:
                opcoes.append((custo[i - 1][j - 1] + 1.0 - sim,
                               'diag'))
            if i > 0 and custo[i - 1][j] < INF:
                opcoes.append((custo[i - 1][j] + 0.55, 'guia'))
            if j > 0 and custo[i][j - 1] < INF:
                opcoes.append((custo[i][j - 1] + 0.55, 'fonte'))
            if opcoes:
                custo[i][j], veio[i][j] = min(opcoes)
    if custo[n - 1][m - 1] == INF:
        return [], None
    caminho = []
    i, j = n - 1, m - 1
    while True:
        caminho.append((i, j, veio[i][j]))
        if i == 0 and j == 0:
            break
        mov = veio[i][j]
        if mov == 'diag':
            i, j = i - 1, j - 1
        elif mov == 'guia':
            i -= 1
        elif mov == 'fonte':
            j -= 1
        else:
            break
    caminho.reverse()
    return caminho, custo[n - 1][m - 1] / max(1, len(caminho))


def _estrutura_refinamento(colocadas, midi, guia, guia_path, ffmpeg,
                           offset_seg):
    """Localiza material do guia sem correspondente na fonte e
    decide (com prova) se é repetição de seção aplicável."""
    num, den = midi['time_sig']
    steps_compasso = max(1, int(round(num * 4.0 / den * 4)))
    seg_compasso = guia['_seg_compasso']
    max_step = max([c['end_step'] for c in colocadas] or [0])
    n_fonte = max(1, int(math.ceil(max_step / steps_compasso)))
    n_guia = max(1, int((guia['duracao_guia_seg'] - offset_seg)
                        / seg_compasso))
    chroma_fonte = _chroma_compassos_fonte(colocadas, steps_compasso,
                                           n_fonte)
    chroma_guia = _chroma_compassos_guia(guia_path, ffmpeg,
                                         seg_compasso, offset_seg,
                                         n_guia)
    caminho, custo_medio = _dtw_compassos(chroma_guia, chroma_fonte)
    diag_sims = [_cos12(chroma_guia[i], chroma_fonte[j])
                 for i, j, mov in caminho if mov == 'diag']
    # correlação de croma compasso a compasso sem repetição
    pares = min(n_guia, n_fonte)
    corr_antes = (round(sum(_cos12(chroma_guia[i], chroma_fonte[i])
                            for i in range(pares)) / pares, 3)
                  if pares else None)
    # trechos consecutivos só-do-guia / só-da-fonte no caminho
    trechos = []
    atual = None
    for i, j, mov in caminho:
        if mov in ('guia', 'fonte'):
            if atual and atual['tipo'] == mov:
                atual['guia_fim'] = i
                atual['fonte_fim'] = j
                atual['compassos'] += 1
            else:
                if atual:
                    trechos.append(atual)
                atual = dict(tipo=mov, guia_ini=i, guia_fim=i,
                             fonte_ini=j, fonte_fim=j, compassos=1)
        else:
            if atual:
                trechos.append(atual)
                atual = None
    if atual:
        trechos.append(atual)
    # RMS por compasso do guia (alinhado: compasso do arranjo c
    # começa em offset + c*seg) e proxy de RMS da fonte
    rms_guia = []
    for c in range(n_guia):
        idx = int((offset_seg + c * seg_compasso) / seg_compasso)
        comp = guia['compassos'][idx] \
            if idx < len(guia['compassos']) else {}
        rms_guia.append(comp.get('rms_dbfs'))
    rms_fonte = [0.0] * n_fonte
    for c in colocadas:
        comp = c['start_step'] // steps_compasso
        if 0 <= comp < n_fonte:
            rms_fonte[comp] += (c['velocity'] / 127.0) ** 2 * max(
                1, c['end_step'] - c['start_step'])
    rms_fonte = [math.sqrt(v) for v in rms_fonte]
    energia_aguda = []
    for c in range(n_guia):
        idx = int((offset_seg + c * seg_compasso) / seg_compasso)
        comp = guia['compassos'][idx] \
            if idx < len(guia['compassos']) else {}
        energia_aguda.append(comp.get('energia_aguda_pct') or 0.0)

    spec = None
    trechos_info = []
    for t in trechos:
        if t['compassos'] < 2:
            continue
        if t['tipo'] == 'fonte':
            trechos_info.append(dict(
                tipo='fonte_sem_correspondente_no_guia',
                compassos_fonte=[t['fonte_ini'] + 1,
                                 t['fonte_fim'] + 1],
                duracao_seg=round(t['compassos'] * seg_compasso, 1),
                acao='mantido (não apago seção da fonte por DTW)'))
            continue
        ini_g, fim_g = t['guia_ini'], t['guia_fim']
        comp = t['compassos']
        insercao = t['fonte_fim'] + 1  # compasso da fonte (0-based)
        # melhor seção anterior da fonte do mesmo tamanho; em
        # empate (loop de acordes repete a frase), prefere a
        # ocorrência mais recente, de intensidade mais próxima
        candidatos = []
        for s in range(0, max(0, insercao - comp) + 1):
            sims = [_cos12(chroma_guia[ini_g + k],
                           chroma_fonte[s + k])
                    for k in range(comp)]
            candidatos.append((s, sum(sims) / comp))
        melhor = None
        if candidatos:
            topo = max(sim for _, sim in candidatos)
            melhor = max((c for c in candidatos
                          if c[1] >= topo - 0.01),
                         key=lambda c: c[0])
        rms_trecho = [r for r in rms_guia[ini_g:fim_g + 1]
                      if r is not None]
        aguda_media = (sum(energia_aguda[ini_g:fim_g + 1]) / comp)
        no_fim = ini_g >= n_fonte - 2
        caindo = (len(rms_trecho) >= 4 and
                  sum(rms_trecho[len(rms_trecho) // 2:])
                  / max(1, len(rms_trecho) - len(rms_trecho) // 2)
                  < sum(rms_trecho[:len(rms_trecho) // 2])
                  / max(1, len(rms_trecho) // 2) - 4)
        outro = bool(no_fim and (aguda_media > 60 or caindo))
        rms_corr = None
        if melhor:
            s = melhor[0]
            rms_corr = _correlacao(
                [r if r is not None else -40.0
                 for r in rms_guia[ini_g:fim_g + 1]],
                rms_fonte[s:s + comp])
        info_t = dict(
            tipo='guia_sem_correspondente_na_fonte',
            compassos_guia=[ini_g + 1, fim_g + 1],
            duracao_seg=round(comp * seg_compasso, 1),
            rms_guia_dbfs=[round(r, 1) if r is not None else None
                           for r in rms_guia[ini_g:fim_g + 1]],
            energia_aguda_media_pct=round(aguda_media, 1),
            melhor_secao_fonte=(dict(
                compassos=[melhor[0] + 1, melhor[0] + comp],
                similaridade_croma=round(melhor[1], 3),
                correlacao_dinamica=rms_corr) if melhor else None))
        aplicar = (melhor and 2 <= comp <= 16
                   and melhor[1] >= 0.82 and not outro
                   and (rms_corr is None or rms_corr >= 0.2)
                   and spec is None)
        if aplicar:
            spec = dict(fonte_inicio_compasso=melhor[0] + 1,
                        compassos=comp,
                        inserir_antes_compasso=insercao + 1,
                        similaridade_croma=round(melhor[1], 3),
                        correlacao_dinamica=rms_corr)
            info_t['acao'] = ('repetição aplicada: compassos %d-%d '
                              'da fonte repetidos antes do compasso '
                              '%d' % (melhor[0] + 1,
                                      melhor[0] + comp,
                                      insercao + 1))
        elif outro:
            info_t['classificacao'] = (
                'provável outro/aplausos/ambiente no fim da '
                'gravação (energia aguda %.0f%%, dinâmica %s); '
                'não é seção repetível do arranjo'
                % (aguda_media,
                   'caindo' if caindo else 'irregular'))
            info_t['acao'] = ('não inventado: duração da fonte '
                              'mantida')
        else:
            info_t['acao'] = (
                'sem confiança p/ repetir (similaridade %s, '
                'dinâmica %s); duração da fonte mantida'
                % (round(melhor[1], 3) if melhor else None, rms_corr))
        trechos_info.append(info_t)
    info = dict(
        metodo='DTW de croma por compasso (guia x fonte alocada), '
               'banda limitada; repetição só com similaridade '
               '>=0,82, dinâmica compatível e fora de outro final',
        compassos_guia=n_guia, compassos_fonte=n_fonte,
        seg_por_compasso=round(seg_compasso, 3),
        duracao_guia_seg=guia['duracao_guia_seg'],
        duracao_fonte_seg=round(n_fonte * seg_compasso, 2),
        dtw_custo_medio=round(custo_medio, 3)
        if custo_medio is not None else None,
        croma_diagonal_dtw=(round(sum(diag_sims) / len(diag_sims), 3)
                            if diag_sims else None),
        correlacao_croma_antes=corr_antes,
        trechos=trechos_info,
        repeticao_aplicada=spec)
    if spec:
        # correlação de croma depois da repetição (simulada)
        ini = spec['fonte_inicio_compasso'] - 1
        ins = spec['inserir_antes_compasso'] - 1
        comp = spec['compassos']
        fonte_depois = (chroma_fonte[:ins]
                        + chroma_fonte[ini:ini + comp]
                        + chroma_fonte[ins:])
        pares = min(n_guia, len(fonte_depois))
        info['correlacao_croma_depois'] = round(
            sum(_cos12(chroma_guia[i], fonte_depois[i])
                for i in range(pares)) / pares, 3)
        info['duracao_depois_seg'] = round(
            (n_fonte + comp) * seg_compasso, 2)
    return info, spec


def _aplicar_repeticao(colocadas, hits, spec, steps_compasso):
    ini = (spec['fonte_inicio_compasso'] - 1) * steps_compasso
    comp = spec['compassos'] * steps_compasso
    ins = (spec['inserir_antes_compasso'] - 1) * steps_compasso
    novas = []
    repetidas = 0
    for c in colocadas:
        copia = dict(c)
        if copia['start_step'] >= ins:
            copia['start_step'] += comp
            copia['end_step'] += comp
        novas.append(copia)
        if ini <= c['start_step'] < ini + comp:
            rep = dict(c)
            rep['start_step'] += ins - ini
            rep['end_step'] += ins - ini
            novas.append(rep)
            repetidas += 1
    novos_hits = []
    hits_repetidos = 0
    for alvo, passo, n, tipo in hits:
        novos_hits.append((alvo, passo + comp if passo >= ins
                           else passo, dict(n), tipo))
        if ini <= passo < ini + comp:
            novos_hits.append((alvo, passo + ins - ini, dict(n),
                               tipo))
            hits_repetidos += 1
    return novas, novos_hits, dict(
        notas_repetidas=repetidas, hits_repetidos=hits_repetidos)


def _refinar_dinamica(colocadas, hits, guia, midi, offset_seg):
    """Dinâmica por compasso + expressão por nota (loudness do
    guia no onset de melodia/baixo), suave e limitada."""
    num, den = midi['time_sig']
    steps_compasso = max(1, int(round(num * 4.0 / den * 4)))
    fatores = guia['_fatores']
    rms_passo = guia.get('_rms_passo') or []
    seg_passo = (guia.get('_bat_guia') or {}).get('seg_passo') \
        or (60.0 / midi['bpm'] / 4)
    offset_passos = int(round(offset_seg / seg_passo))
    # mediana de RMS por compasso do guia
    mediana_bar = []
    for c in range(len(fatores)):
        trecho = sorted(rms_passo[c * steps_compasso:
                                  (c + 1) * steps_compasso])
        mediana_bar.append(trecho[len(trecho) // 2] if trecho
                           else 0.0)

    def vel_barra(notas):
        soma = defaultdict(float)
        cont = defaultdict(int)
        for c in notas:
            bar = (c['start_step'] + offset_passos) // steps_compasso
            soma[bar] += c['velocity']
            cont[bar] += 1
        return {b: soma[b] / cont[b] for b in soma}

    antes = vel_barra(colocadas)
    alteradas = Counter()
    fatores_usados = []
    for c in colocadas:
        passo_guia = c['start_step'] + offset_passos
        bar = passo_guia // steps_compasso
        f_bar = fatores[min(bar, len(fatores) - 1)] if fatores \
            else 1.0
        f_nota = 1.0
        if c['funcao'] in ('melodia', 'baixo') \
                and 0 <= passo_guia < len(rms_passo):
            med = mediana_bar[bar] if bar < len(mediana_bar) else 0.0
            rms_on = rms_passo[passo_guia]
            if med > 1e-5 and rms_on > 1e-5:
                f_nota = max(0.88, min(1.10, (rms_on / med) ** 0.25))
        f = max(0.68, min(1.18, f_bar * f_nota))
        if c['funcao'] == 'melodia':
            f = max(0.82, f)
        if abs(f - 1.0) < 0.005:
            continue
        nova = int(round(c['velocity'] * f))
        if c['funcao'] == 'melodia':
            nova = max(64, nova)
        nova = max(1, min(127, nova))
        if nova != c['velocity']:
            c['velocity'] = nova
            alteradas[c['funcao']] += 1
            fatores_usados.append(f)
    hits_novos = []
    hits_alterados = 0
    for alvo, passo, n, tipo in hits:
        bar = (passo + offset_passos) // steps_compasso
        f = fatores[min(bar, len(fatores) - 1)] if fatores else 1.0
        f = max(0.75, min(1.15, f))
        copia = dict(n)
        if abs(f - 1.0) >= 0.005:
            copia['velocity'] = max(1, min(127, int(round(
                n['velocity'] * f))))
            if copia['velocity'] != n['velocity']:
                hits_alterados += 1
        hits_novos.append((alvo, passo, copia, tipo))
    depois = vel_barra(colocadas)
    rms_guia_bar = [c['rms_dbfs'] for c in guia['compassos']]
    bars = sorted(set(antes) & set(depois))
    info = dict(
        metodo='fator de compasso do guia (RMS vs mediana, '
                'suavizado, 0,7-1,15) x loudness no onset '
                '(melodia/baixo, expoente 0,25, limitado '
                '0,88-1,10); melodia com piso velocity 64',
        notas_alteradas=dict(alteradas),
        hits_alterados=hits_alterados,
        fator_minimo=round(min(fatores_usados), 3)
        if fatores_usados else 1.0,
        fator_maximo=round(max(fatores_usados), 3)
        if fatores_usados else 1.0,
        correlacao_dinamica_antes=_correlacao(
            [rms_guia_bar[b] if b < len(rms_guia_bar) else None
             for b in bars], [antes[b] for b in bars]),
        correlacao_dinamica_depois=_correlacao(
            [rms_guia_bar[b] if b < len(rms_guia_bar) else None
             for b in bars], [depois[b] for b in bars]))
    return hits_novos, info


def _metricas_bateria(hits, guia, offset_passos, total_steps):
    bat = guia.get('_bat_guia') or {}
    limite = total_steps + offset_passos
    guia_hits = {'kick': sorted(s for s in bat.get('kicks', [])
                                if s < limite),
                 'snare': sorted(s for s in bat.get('snares', [])
                                 if s < limite)}
    arr = {'kick': sorted(p + offset_passos
                          for _, p, _, t in hits if t == 'kick'),
           'snare': sorted(p + offset_passos
                           for _, p, _, t in hits if t == 'snare')}

    def casa(a, conjunto):
        return any(abs(a - b) <= 1 for b in conjunto)

    resultado = {}
    for tipo in ('kick', 'snare'):
        g, a = guia_hits[tipo], arr[tipo]
        tp_guia = sum(1 for s in g if casa(s, set(a)))
        tp_arr = sum(1 for s in a if casa(s, set(g)))
        resultado[tipo] = dict(
            guia=len(g), arranjo=len(a),
            recall=round(tp_guia / len(g), 3) if g else None,
            precisao=round(tp_arr / len(a), 3) if a else None)
    return resultado


def _refinar_bateria(hits, guia, midi, perfil, offset_seg,
                     total_steps):
    """Bateria contra o guia: adiciona hit forte que falta,
    rebaixa hit em compasso quieto e sem bateria no guia."""
    bat = guia.get('_bat_guia') or {}
    seg_passo = bat.get('seg_passo') or (60.0 / midi['bpm'] / 4)
    offset_passos = int(round(offset_seg / seg_passo))
    num, den = midi['time_sig']
    steps_compasso = max(1, int(round(num * 4.0 / den * 4)))
    antes = _metricas_bateria(hits, guia, offset_passos, total_steps)
    prof = PERFIS[perfil]
    ocupados = set((a, p) for a, p, _, _ in hits)
    existentes = {'kick': set(p + offset_passos
                              for _, p, _, t in hits
                              if t == 'kick'),
                  'snare': set(p + offset_passos
                               for _, p, _, t in hits
                               if t == 'snare')}
    adicionados = Counter()
    novos = list(hits)
    for tipo, chave, fluxo_chave, pitch in (
            ('kick', 'kicks', 'fluxo_grave', 36),
            ('snare', 'snares', 'fluxo_agudo', 38)):
        detectados = [s for s in bat.get(chave, [])
                      if s < total_steps + offset_passos]
        fluxo = bat.get(fluxo_chave) or []
        if not detectados or not fluxo:
            continue
        fluxos_det = sorted(fluxo[s] for s in detectados
                            if s < len(fluxo))
        if not fluxos_det:
            continue
        limiar = fluxos_det[int(len(fluxos_det) * 0.8)]
        faltando = [s for s in detectados
                    if s >= offset_passos
                    and not any(abs(s - e) <= 1
                                for e in existentes[tipo])
                    and s < len(fluxo) and fluxo[s] >= limiar]
        faltando.sort(key=lambda s: -fluxo[s])
        teto = max(4, int(0.15 * max(1, len(existentes[tipo]))))
        for s in faltando[:teto]:
            passo = s - offset_passos
            if passo < 0 or passo >= total_steps:
                continue
            for alvo in prof['bateria_alvos'][tipo]:
                if (alvo, passo) not in ocupados:
                    pos = (sum(1 for f in fluxos_det
                               if f <= fluxo[s])
                           / len(fluxos_det))
                    nota = dict(channel=9, pitch=pitch,
                                velocity=int(84 + 28 * pos),
                                start_step=passo,
                                end_step=passo + 1)
                    novos.append((alvo, passo, nota, tipo))
                    ocupados.add((alvo, passo))
                    adicionados[tipo] += 1
                    break
    # rebaixar: compasso sem kick/snare no guia E quieto
    # (intro ou muito abaixo da mediana) — conservador p/ não
    # apagar bateria boa por detecção fraca no meio da música
    compassos_guia_bat = set(
        s // steps_compasso
        for s in bat.get('kicks', []) + bat.get('snares', []))
    rms_bars = [c['rms_dbfs'] for c in guia['compassos']
                if c['rms_dbfs'] is not None]
    mediana_rms = sorted(rms_bars)[len(rms_bars) // 2] \
        if rms_bars else -20.0
    n_compassos = max(1, total_steps // steps_compasso)
    rebaixados = Counter()
    finais = []
    for alvo, passo, n, tipo in novos:
        bar_guia = (passo + offset_passos) // steps_compasso
        rms_bar = (guia['compassos'][bar_guia]['rms_dbfs']
                   if bar_guia < len(guia['compassos']) else None)
        quieto = (rms_bar is not None
                  and rms_bar < mediana_rms - 8)
        intro = (passo // steps_compasso) < max(
            2, int(n_compassos * 0.25))
        if bar_guia not in compassos_guia_bat \
                and (quieto or intro) and rms_bar is not None \
                and rms_bar < mediana_rms - 3:
            copia = dict(n)
            copia['velocity'] = max(1, int(round(
                n['velocity'] * 0.7)))
            if copia['velocity'] != n['velocity']:
                rebaixados[tipo] += 1
            finais.append((alvo, passo, copia, tipo))
        else:
            finais.append((alvo, passo, n, tipo))
    depois = _metricas_bateria(finais, guia, offset_passos,
                               total_steps)
    info = dict(
        metodo='onsets kick/snare do guia x hits do arranjo '
                '(tolerância ±1 passo); adiciona só fluxo forte '
                '(>=p80 dos detectados, teto 15% do existente); '
                'rebaixa x0,7 só em compasso sem bateria no guia '
                'e quieto (intro ou <mediana-8dB)',
        adicionados=dict(adicionados),
        rebaixados=dict(rebaixados),
        metricas_antes=antes, metricas_depois=depois)
    return finais, info


def _imagem_estereo_e_reverb(path, ffmpeg, seg_compasso):
    """Imagem estéreo (largura, balanço, bandas L/R) e cauda de
    reverberação estimada do guia."""
    esq, dir_, sr, metodo = _decodificar_estereo(path, ffmpeg)
    n = min(len(esq), len(dir_))
    esq, dir_ = esq[:n], dir_[:n]
    e_mid = e_side = e_l = e_r = 0.0
    for i in range(0, n, 2):
        mid = (esq[i] + dir_[i]) / 2
        side = (esq[i] - dir_[i]) / 2
        e_mid += mid * mid
        e_side += side * side
        e_l += esq[i] * esq[i]
        e_r += dir_[i] * dir_[i]
    largura = e_side / (e_mid + e_side) if (e_mid + e_side) > 0 \
        else 0.0
    balanco = (10 * math.log10(e_l / e_r)
               if e_l > 0 and e_r > 0 else 0.0)
    # energia L/R por banda (FFT janelas esparsas)
    janela = 2048
    hann = [0.5 - 0.5 * math.cos(2 * math.pi * i / (janela - 1))
            for i in range(janela)]
    bandas = {'grave': [0.0, 0.0], 'medio': [0.0, 0.0],
              'agudo': [0.0, 0.0]}
    for inicio in range(0, max(1, n - janela), 16384):
        for canal, amostras in enumerate((esq, dir_)):
            trecho = [amostras[inicio + i] * hann[i]
                      for i in range(janela)]
            mags = _fft_magnitudes(trecho)
            for k, m in enumerate(mags):
                freq = k * sr / janela
                banda = ('grave' if freq < 250
                         else 'medio' if freq <= 4000 else 'agudo')
                bandas[banda][canal] += m * m
    bandas_lr = {}
    for banda, (el, er) in bandas.items():
        bandas_lr[banda] = dict(
            esquerda_pct=round(100 * el / (el + er), 1)
            if (el + er) > 0 else None,
            direita_pct=round(100 * er / (el + er), 1)
            if (el + er) > 0 else None)
    # cauda: RMS 0,35-0,65s após picos fortes, sem pico novo
    mono = [(esq[i] + dir_[i]) / 2 for i in range(0, n, 2)]
    sr_mono = sr / 2
    janela_rms = max(1, int(sr_mono * 0.05))
    envelope = []
    for i in range(0, len(mono) - janela_rms, janela_rms):
        trecho = mono[i:i + janela_rms]
        envelope.append(math.sqrt(
            sum(a * a for a in trecho) / len(trecho)))
    caudas = []
    if envelope:
        ordenado = sorted(envelope)
        p85 = ordenado[int(len(ordenado) * 0.85)]
        passo_cauda = int(0.35 / 0.05)
        fim_cauda = int(0.65 / 0.05)
        for i in range(4, len(envelope) - fim_cauda):
            if envelope[i] < p85:
                continue
            if envelope[i] != max(envelope[i - 4:i + 5]):
                continue
            cauda = envelope[i + passo_cauda:i + fim_cauda]
            if cauda and max(cauda) < envelope[i] * 0.95:
                caudas.append(sum(cauda) / len(cauda)
                              / envelope[i])
    cauda_med = (sorted(caudas)[len(caudas) // 2]
                 if caudas else None)
    return dict(
        metodo=metodo,
        largura_estereo=round(largura, 3),
        balanco_lr_db=round(balanco, 2),
        bandas_lr=bandas_lr,
        cauda_reverb=round(cauda_med, 3)
        if cauda_med is not None else None,
        picos_cauda_medidos=len(caudas))


def _pan_eco_refinamento(infos, midi, imagem, seg_passo=0.25):
    """Pan duro da harmonia + eco PSG, conforme guia e fonte."""
    largura = imagem.get('largura_estereo') or 0.0
    cauda = imagem.get('cauda_reverb')
    pan = {}
    canais_harm = [ch for ch in sorted(infos)
                   if infos[ch]['funcao'] in (
                       'harmonia', 'contramelodia', 'arpejo',
                       'ritmica')
                   and infos[ch].get('notas', 0) > 0]
    if largura >= 0.04:
        alterna = 0
        for ch in canais_harm:
            valores = midi['pan_values'].get(ch) or [64]
            pan_fonte = sorted(valores)[len(valores) // 2]
            if pan_fonte < 56:
                pan[ch] = 'esquerda'
            elif pan_fonte > 72:
                pan[ch] = 'direita'
            else:
                pan[ch] = ('esquerda' if alterna % 2 == 0
                           else 'direita')
                alterna += 1
    eco = None
    # eco só em guia estéreo reverberante (gravação ao vivo);
    # cauda alta em guia mono/denso é nota sustentada, não reverb
    if cauda is not None and cauda >= 0.40 and largura >= 0.03:
        delay = max(2, min(6, int(round(0.35 / seg_passo))))
        eco = dict(delay_passos=delay, volume=8)
    ajustes = {}
    if pan:
        ajustes['pan_por_canal_fonte'] = pan
    if eco:
        ajustes['eco_melodia'] = eco
    info = dict(
        imagem_guia=imagem,
        pan_aplicado={str(k): v for k, v in sorted(pan.items())},
        regra_pan=('harmonia/contramelodia/arpejo/ritmica em pan '
                   'duro L/R pelo pan MIDI da fonte (extremos) ou '
                   'alternando; melodia/baixo/bateria no centro; '
                   'PSG do Mega Drive é mono (sem pan)'
                   if pan else
                   'guia estreito (largura <0,04): sem pan'),
        eco_melodia=eco,
        regra_eco=('eco PSG curto (%d passos ~0,35s, volume '
                   '8/15) na melodia: cauda do guia %.3f >= 0,40 '
                   'e largura %.3f >= 0,03 (reverberante)'
                   % (eco['delay_passos'], cauda, largura)
                   if eco else
                   'sem eco: cauda %s/largura %s abaixo do '
                   'limiar de guia reverberante' % (cauda, largura)))
    return ajustes, info


def _candidato_timbre(atual, metricas):
    """Próximo ajuste global a partir da distância medida.
    Devolve None se já está perto o bastante."""
    if not metricas or metricas.get('distancia') is None:
        return None
    cent_g = metricas.get('centroide_guia_hz')
    cent_r = metricas.get('centroide_render_hz')
    if not cent_g or not cent_r:
        return None
    razao = cent_r / cent_g
    bandas_g = metricas.get('bandas_guia') or {}
    bandas_r = metricas.get('bandas_render') or {}
    novo = dict(atual)
    novo['vol_funcao'] = dict(atual.get('vol_funcao') or {})
    mudou = False
    # brilho: TL de modulador menor = mais harmônicos
    if razao < 0.80:
        novo['brilho'] = max(-8, atual.get('brilho', 0) - 4)
        novo['fb_delta'] = min(2, atual.get('fb_delta', 0) + 1)
        mudou = True
    elif razao < 0.92:
        novo['brilho'] = max(-8, atual.get('brilho', 0) - 2)
        mudou = True
    elif razao > 1.25:
        novo['brilho'] = min(8, atual.get('brilho', 0) + 4)
        mudou = True
    elif razao > 1.10:
        novo['brilho'] = min(8, atual.get('brilho', 0) + 2)
        mudou = True
    dif_agudo = (bandas_r.get('agudo') or 0) \
        - (bandas_g.get('agudo') or 0)
    if dif_agudo < -0.04:
        novo['vol_noise_delta'] = min(
            2, atual.get('vol_noise_delta', 0) + 1)
        novo['vol_psg_delta'] = min(
            2, atual.get('vol_psg_delta', 0) + 1)
        mudou = True
    elif dif_agudo > 0.04:
        novo['vol_noise_delta'] = max(
            -2, atual.get('vol_noise_delta', 0) - 1)
        mudou = True
    dif_grave = (bandas_r.get('grave') or 0) \
        - (bandas_g.get('grave') or 0)
    if dif_grave > 0.06:
        novo['vol_funcao']['baixo'] = max(
            -4, novo['vol_funcao'].get('baixo', 0) - 2)
        mudou = True
    elif dif_grave < -0.06:
        novo['vol_funcao']['baixo'] = min(
            3, novo['vol_funcao'].get('baixo', 0) + 2)
        mudou = True
    dif_medio = (bandas_r.get('medio') or 0) \
        - (bandas_g.get('medio') or 0)
    if dif_medio > 0.08:
        novo['vol_funcao']['harmonia'] = max(
            -4, novo['vol_funcao'].get('harmonia', 0) - 2)
        mudou = True
    pico = metricas.get('pico_dbfs')
    if pico is not None and pico > -0.5:
        # segurança contra clipping: baixa a base primeiro;
        # melodia só 1-2 colunas (~1,5 dB) se o pico insistir
        if pico > -0.3:
            novo['vol_funcao']['melodia'] = max(
                -2, novo['vol_funcao'].get('melodia', 0) - 1)
        for funcao in ('harmonia', 'contramelodia', 'ritmica',
                       'arpejo'):
            novo['vol_funcao'][funcao] = max(
                -5, novo['vol_funcao'].get(funcao, 0) - 2)
        novo['vol_funcao']['baixo'] = max(
            -5, novo['vol_funcao'].get('baixo', 0) - 1)
        novo['vol_bateria_delta'] = max(
            -3, atual.get('vol_bateria_delta', 0) - 1)
        mudou = True
    return novo if mudou else None


def _resumo_ajustes(ajustes):
    return {k: v for k, v in ajustes.items()
            if k not in ('pan_por_canal_fonte',)}


def _refinar_timbre(colocadas, hits, total_steps, midi, titulo,
                    comentario, guia, guia_path, ffmpeg, offset_seg,
                    ajustes_base, furnace_bin, perfil='dualpcm'):
    """Iteração de timbre: renderiza (trecho de até ~120 s p/
    medir), compara espectro por compasso com o guia e ajusta
    brilho/feedback/volumes globais seguros. Fica com o melhor
    medido; se nada melhorar, volta ao ajuste base."""
    import tempfile
    seg_compasso = guia['_seg_compasso']
    num, den = midi['time_sig']
    steps_compasso = max(1, int(round(num * 4.0 / den * 4)))
    # trecho de avaliação: até 120 s, em compassos inteiros
    max_bars = max(4, int(120 / seg_compasso))
    total_av = min(total_steps, max_bars * steps_compasso)
    total_av = int(math.ceil(total_av / 64.0)) * 64
    col_av = [c for c in colocadas if c['start_step'] < total_av]
    hits_av = [h for h in hits if h[1] < total_av]
    amostras_guia, sr_guia, _ = _decodificar_guia(guia_path,
                                                   ffmpeg=ffmpeg)
    guia_bars = _espectro_compassos(
        amostras_guia, sr_guia, seg_compasso,
        offset_seg=offset_seg,
        n_compassos=total_av // steps_compasso)

    def avaliar(ajustes):
        linhas, instrumentos, sample_blocks, _ = montar_linhas(
            col_av, hits_av, total_av, ajustes=ajustes or None,
            perfil=perfil)
        fur = build_fur(titulo, midi['bpm'], total_av, linhas,
                        instrumentos, sample_blocks, comentario,
                        perfil=perfil)
        fd, fur_tmp = tempfile.mkstemp(suffix='.fur',
                                       prefix='mid2md-timbre-')
        os.close(fd)
        wav_tmp = fur_tmp + '.wav'
        try:
            open(fur_tmp, 'wb').write(fur)
            _rodar([furnace_bin, '-console', '-loglevel', 'error',
                    '-loops', '0', '-output', wav_tmp, fur_tmp])
            amostras, sr = _ler_wav_mono(wav_tmp)
            wav_info = analisar_wav(wav_tmp)
        finally:
            for p in (fur_tmp, wav_tmp):
                if os.path.exists(p):
                    os.remove(p)
        render_bars = _espectro_compassos(
            amostras, sr, seg_compasso,
            n_compassos=total_av // steps_compasso)
        metricas = _distancia_espectral(guia_bars, render_bars)
        pico = wav_info.get('pico_dbfs')
        penalidade = (max(0.0, pico + 0.5) * 0.2
                      if pico is not None else 0.0)
        metricas['pico_dbfs'] = pico
        metricas['rms_dbfs'] = wav_info.get('rms_dbfs')
        metricas['pontuacao'] = (
            round(metricas['distancia'] + penalidade, 4)
            if metricas.get('distancia') is not None else None)
        return metricas

    iteracoes = []
    atual = dict(ajustes_base)
    melhor_ajustes = dict(atual)
    melhor_metricas = avaliar(atual)
    iteracoes.append(dict(iteracao=0, ajustes=_resumo_ajustes(atual),
                          metricas=melhor_metricas))
    for i in range(1, 4):
        candidato = _candidato_timbre(atual, iteracoes[-1]['metricas'])
        if candidato is None:
            break
        metricas = avaliar(candidato)
        iteracoes.append(dict(
            iteracao=i, ajustes=_resumo_ajustes(candidato),
            metricas=metricas))
        atual = candidato
        if metricas.get('pontuacao') is not None and (
                melhor_metricas.get('pontuacao') is None
                or metricas['pontuacao']
                < melhor_metricas['pontuacao'] - 0.003):
            melhor_ajustes = dict(candidato)
            melhor_metricas = metricas
        else:
            break
    info = dict(
        aplicado=True,
        metodo='render Furnace de trecho de até 120s, espectro '
               'por compasso (centroide + bandas grave/médio/'
               'agudo) vs guia; ajustes globais: TL de '
               'moduladores (brilho), feedback, volume '
               'PSG/noise/baixo/harmonia; pico com penalidade; '
               'melodia nunca rebaixada',
        trecho_avaliado_seg=round(
            (total_av // steps_compasso) * seg_compasso, 1),
        iteracoes=iteracoes,
        ajustes_escolhidos=_resumo_ajustes(melhor_ajustes),
        distancia_antes=iteracoes[0]['metricas'].get('distancia'),
        distancia_depois=melhor_metricas.get('distancia'))
    return melhor_ajustes, info



# ---------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------


def _carregar_sample_programa(spec):
    """--sample-programa PROGRAMA=ARQUIVO: sample de verdade (.sf2
    preset do programa, ou .wav) p/ tocar no PCM as notas daquele
    programa GM, no lugar do patch FM (ex.: 55=Impact_Hit.sf2 troca
    o Orchestral Hit pelo sample do usuário). Devolve (programa,
    dict p/ mod_samples)."""
    if '=' not in spec:
        raise ErroUso('--sample-programa espera PROGRAMA=ARQUIVO '
                      '(ex.: 55=Impact_Hit.sf2)')
    prog_s, caminho = spec.split('=', 1)
    caminho = os.path.expanduser(caminho)
    try:
        programa = int(prog_s)
    except ValueError:
        raise ErroUso('--sample-programa: programa inválido %r'
                      % prog_s)
    if not os.path.exists(caminho):
        raise ErroUso('--sample-programa: arquivo não encontrado: %s'
                      % caminho)
    ext = os.path.splitext(caminho)[1].lower()
    nome = os.path.splitext(os.path.basename(caminho))[0]
    if ext == '.sf2':
        dados = open(caminho, 'rb').read()
        # preset do programa -> zonas do instrumento -> sample
        def _chunks(off, end):
            while off + 8 <= end:
                cid = dados[off:off + 4]
                sz = struct.unpack('<I', dados[off + 4:off + 8])[0]
                yield cid, off + 8, sz
                off += 8 + sz + (sz & 1)
        smpl = None
        pdta = {}
        for cid, off, sz in _chunks(12, len(dados)):
            if cid != b'LIST':
                continue
            tipo = dados[off:off + 4]
            for c2, o2, s2 in _chunks(off + 4, off + sz):
                if tipo == b'sdta' and c2 == b'smpl':
                    smpl = (o2, s2)
                elif tipo == b'pdta':
                    pdta[c2] = (o2, s2)
        if smpl is None or b'phdr' not in pdta:
            raise ErroUso('--sample-programa: .sf2 sem preset/sample '
                          'legível: %s' % caminho)
        o, sz = pdta[b'phdr']
        preset = None
        for i in range(sz // 38):
            r = dados[o + i * 38:o + (i + 1) * 38]
            nome_p = r[:20].split(b'\0')[0].decode('latin1')
            pr, bank, bag = struct.unpack('<HHH', r[20:26])
            if pr == programa and nome_p != 'EOP':
                preset = (nome_p, bag)
                break
        if preset is None:
            raise ErroUso('--sample-programa: nenhum preset do '
                          'programa %d em %s' % (programa, caminho))
        nome = preset[0]
        # instrumento via pgen (gen 41) da zona do preset
        o, sz = pdta[b'pbag']
        # zonas do preset: bags ate o bag do proximo preset (EOP)
        o_phdr, sz_phdr = pdta[b'phdr']
        bag_fim = sz // 4 - 1
        for i in range(sz_phdr // 38):
            r = dados[o_phdr + i * 38:o_phdr + (i + 1) * 38]
            bag_i = struct.unpack('<H', r[24:26])[0]
            if bag_i > preset[1]:
                bag_fim = bag_i
                break
        gen_ini = struct.unpack('<H', dados[o + preset[1] * 4:
                                            o + preset[1] * 4 + 2])[0]
        gen_fim = struct.unpack('<H', dados[o + bag_fim * 4:
                                            o + bag_fim * 4 + 2])[0]
        o, sz = pdta[b'pgen']
        inst_idx = None
        for j in range(gen_ini, gen_fim):
            op, amt = struct.unpack('<Hh', dados[o + j * 4:
                                                 o + j * 4 + 4])
            if op == 41:
                inst_idx = amt
        if inst_idx is None:
            raise ErroUso('--sample-programa: preset sem instrumento')
        o, sz = pdta[b'inst']
        ibag_ini = struct.unpack('<H', dados[o + inst_idx * 22 + 20:
                                             o + inst_idx * 22 + 22])[0]
        ibag_fim = struct.unpack(
            '<H', dados[o + (inst_idx + 1) * 22 + 20:
                        o + (inst_idx + 1) * 22 + 22])[0]
        o_bag, _ = pdta[b'ibag']
        o_gen, _ = pdta[b'igen']
        o_shdr, _ = pdta[b'shdr']
        zonas = []
        gens_global = {}
        for b in range(ibag_ini, ibag_fim):
            g_ini = struct.unpack('<H', dados[o_bag + b * 4:
                                              o_bag + b * 4 + 2])[0]
            g_fim = struct.unpack('<H', dados[o_bag + (b + 1) * 4:
                                              o_bag + (b + 1) * 4 + 2])[0]
            gens = {}
            for j in range(g_ini, g_fim):
                op, amt = struct.unpack('<Hh', dados[o_gen + j * 4:
                                                     o_gen + j * 4 + 4])
                gens[op] = amt
            if 53 not in gens:
                # zona global do instrumento: vale p/ as demais
                gens_global = gens
                continue
            gens = {**gens_global, **gens}
            r = dados[o_shdr + gens[53] * 46:
                      o_shdr + (gens[53] + 1) * 46]
            ini, fim, _ls, _le, taxa = struct.unpack('<IIIII', r[20:40])
            ini += gens.get(4, 0) * 32768 + gens.get(0, 0)
            fim += gens.get(12, 0) * 32768 + gens.get(1, 0)
            # raiz real da zona: overridingRootKey (gen 58) manda
            # sobre o shdr; coarse/fine tune (51/52) são somados
            # à altura tocada (fine -147 = toca 1,47 semitom
            # abaixo), então a raiz efetiva p/ a fórmula
            # nota-raiz é root - coarse - fine/100. Ignorar o
            # root tocava o Impact Hit do Athrio 2 oitavas
            # acima (raiz 84 lida como 60, "muito silencioso");
            # somar o fine em vez de subtrair deixava o hit
            # 2,94 semitons acima do tom ("fora de tom").
            raiz_zona = gens.get(58, r[40] or 60) \
                - gens.get(51, 0) - gens.get(52, 0) / 100.0
            atenuacao_db = gens.get(48, 0) / 10.0
            zonas.append((ini, fim, taxa, raiz_zona,
                          atenuacao_db))
        if not zonas:
            raise ErroUso('--sample-programa: preset sem zona de '
                          'sample')
        # mistura as zonas (estéreo L/R) em mono
        n = max(f - i for i, f, _t, _r, _a in zonas)
        taxa = zonas[0][2]
        raiz = zonas[0][3]
        mono = [0.0] * n
        for ini, fim, _t, _r, atenuacao_db in zonas:
            # initialAttenuation (gen 48, centibels) da zona
            ganho_zona = 10 ** (-atenuacao_db / 20.0) / len(zonas)
            for k in range(fim - ini):
                v = struct.unpack(
                    '<h', dados[smpl[0] + (ini + k) * 2:
                                smpl[0] + (ini + k) * 2 + 2])[0]
                mono[k] += v * ganho_zona
    elif ext == '.wav':
        import wave as _wave
        with _wave.open(caminho, 'rb') as w:
            taxa = w.getframerate()
            canais = w.getnchannels()
            largura = w.getsampwidth()
            bruto = w.readframes(w.getnframes())
        if largura != 2:
            raise ErroUso('--sample-programa: .wav precisa ser '
                          '16-bit')
        vals = struct.unpack('<%dh' % (len(bruto) // 2), bruto)
        mono = [sum(vals[i:i + canais]) / canais
                for i in range(0, len(vals), canais)]
        raiz = 60
    else:
        raise ErroUso('--sample-programa: formato não suportado '
                      '%s (use .sf2 ou .wav)' % ext)
    # reamostra p/ 13.750 Hz unsigned 8-bit, teto 1,2 s declarado
    max_n = int(taxa * 1.2)
    truncado = len(mono) > max_n
    mono = mono[:max_n]
    saida_n = max(1, int(len(mono) * SR_PCM_MOD / taxa))
    pico = max((abs(v) for v in mono), default=1) or 1
    ganho = 120.0 / pico
    out = bytearray()
    for i in range(saida_n):
        pos = i * taxa / SR_PCM_MOD
        i0 = int(pos)
        i1 = min(len(mono) - 1, i0 + 1)
        frac = pos - i0
        v = mono[i0] * (1 - frac) + mono[i1] * frac
        if i > saida_n * 0.95:
            v *= (saida_n - i) / max(1, saida_n * 0.05)
        out.append(max(0, min(255, round(128 + v * ganho))))
    # presença: sample de impacto tem crest alto (pico normalizado
    # mas RMS ~18 dB abaixo) e some na mix; saturação suave igual
    # à da bateria PCM sobe o corpo sem estourar o pico
    u8_final = _sample_reforcado(bytes(out), ganho=2.8,
                                 cauda=False)
    return programa, dict(
        nome='SAMPLE %s (programa %d)' % (nome, programa),
        u8=u8_final, truncado=truncado, nota_base=raiz,
        origem=os.path.basename(caminho), prioritario=True,
        duracao_seg=round(len(mono) / taxa, 3))


def arranjar(entrada, dir_saida, titulo=None, amostra_seg=60,
             fazer_exports=True, driver='dualpcm', loop=False,
             furnace=None, ffmpeg=None, mp3_guia=None, mp3_mix=False,
             nome_base=None, origem=None, entradas_extra=(),
             bpm_override=None, estrito_mp3=False,
             sem_bateria_guia=False, refinar=None,
             preencher=True, reforco_pcm=True,
             vocal=False, vocal_modelo=None, vocal_limiar=0.35,
             vocal_stem=None, patches=None, mod_sample='auto',
             sample_programa=()):
    if vocal or vocal_stem:
        if not mp3_guia:
            raise ErroUso('--vocal exige o guia com a voz: '
                          '--mp3 guia.mp3 --vocal')
        if driver != 'dualpcm':
            raise ErroUso(
                '--vocal só no perfil DualPCM (a voz ocupa o PCM2 '
                'e o kick fica no PCM1). No PCM mono a voz tomaria '
                'o único PCM e a bateria inteira cairia p/ o '
                'noise; no SMPS não há sample de voz. Rode com '
                '--driver dualpcm ou sem --vocal.')
        if not 0.0 < vocal_limiar <= 1.0:
            raise ErroUso('--vocal-limiar deve ficar entre 0 e 1 '
                          '(fração do compasso vocal mais forte; '
                          'padrão 0.35).')
        if not vocal_stem and mp3_guia and os.path.exists(mp3_guia):
            # falha cedo, antes do arranjo: sem cache e sem
            # separador, não há voz p/ tocar
            cache = _caminho_cache_vocal(
                mp3_guia, vocal_modelo or MODELO_VOCAL_PADRAO)
            if not os.path.exists(cache) and \
                    not _achar_audio_separator():
                raise ErroUso(_instrucoes_vocal())
    patches = patches or {}
    auditoria_patches = aplicar_patches(
        patches.get('patch'), patches.get('patch_familia'),
        patches.get('patches'))
    os.makedirs(dir_saida, exist_ok=True)
    fontes_info = None
    fontes_resumo = None
    guia = None
    guia_resumo = None
    estrito_resumo = None
    mod_info = None
    eh_mod = os.path.splitext(entrada)[1].lower() == '.mod'
    if eh_mod and (estrito_mp3 or entradas_extra):
        raise ErroUso('.mod é fonte única: modo estrito/multi-'
                      'fonte são p/ .mid + guia. Com .mod, o guia '
                      '(--mp3) entra como relatório/--mp3-mix.')
    if eh_mod:
        try:
            midi, mod_info = parse_mod(entrada,
                                       modo_sample=mod_sample)
        except ValueError as e:
            raise ErroUso(str(e))
        for chave, p in mod_info['patches_mod'].items():
            PATCHES[chave] = p['patch']
            PATCHES_CUSTOM[chave] = p
        if bpm_override:
            midi['bpm'] = bpm_override
            midi['dominant_us'] = 60e6 / bpm_override
        if mp3_guia:
            guia = analisar_guia(mp3_guia, midi, ffmpeg=ffmpeg)
        infos = analisar_canais(midi)
    elif estrito_mp3:
        if not mp3_guia:
            raise ErroUso('--estrito-mp3 exige o guia: '
                          '--mp3 guia.mp3 --estrito-mp3')
        midi, infos, fontes_info = selecionar_estrito(
            [entrada] + list(entradas_extra), mp3_guia,
            ffmpeg=ffmpeg, bpm_override=bpm_override)
        fontes_path = os.path.join(dir_saida, 'fontes.json')
        with open(fontes_path, 'w', encoding='utf-8') as f:
            json.dump(fontes_info, f, ensure_ascii=False, indent=1)
        fontes_resumo = dict(
            json='fontes.json', metodo=fontes_info['metodo'],
            fonte_principal=fontes_info['fonte_principal'],
            alinhamento_aplicado=fontes_info['alinhamento_aplicado'],
            extras_aceitas=fontes_info['extras_aceitas'],
            extras_rejeitadas=len(fontes_info['extras_rejeitadas']),
            diagnostico=fontes_info['diagnostico'])
        guia = analisar_guia(mp3_guia, midi, ffmpeg=ffmpeg)
    elif entradas_extra:
        ref = parse_midi(entrada)
        if bpm_override:
            ref['bpm'] = bpm_override
        if mp3_guia:
            guia = analisar_guia(mp3_guia, ref, ffmpeg=ffmpeg)
        midi, infos, fontes_info = selecionar_fontes(
            [entrada] + list(entradas_extra), guia=guia,
            bpm_override=bpm_override)
        fontes_path = os.path.join(dir_saida, 'fontes.json')
        with open(fontes_path, 'w', encoding='utf-8') as f:
            json.dump(fontes_info, f, ensure_ascii=False, indent=1)
        fontes_resumo = dict(
            json='fontes.json',
            arquivos=[f['arquivo'] for f in fontes_info['fontes']],
            selecao=fontes_info['selecao'],
            com_guia_mp3=fontes_info['com_guia_mp3'])
    else:
        midi = parse_midi(entrada)
        if bpm_override:
            midi['bpm'] = bpm_override
            midi['dominant_us'] = 60e6 / bpm_override
        if mp3_guia:
            guia = analisar_guia(mp3_guia, midi, ffmpeg=ffmpeg)
        infos = analisar_canais(midi)
    samples_programa = []
    for spec in sample_programa or ():
        programa_sp, info_sp = _carregar_sample_programa(spec)
        idx_sp = len(samples_programa)
        samples_programa.append(info_sp)
        # um hit por passo: pares de oitava viram um hit (o de
        # maior velocity), o sample toca na altura dele
        por_passo = {}
        for n in midi['notes']:
            if n.get('program') == programa_sp and \
                    not infos[n['channel']]['bateria']:
                atual = por_passo.get(n['start_step']
                                      if 'start_step' in n else None)
                por_passo.setdefault('__pendente__', []).append(n)
        for n in por_passo.get('__pendente__', []):
            n['sample_programa_idx'] = idx_sp
    quant = quantizar(midi)
    if samples_programa:
        # depois de quantizar: dedupe por passo e marca p/ PCM
        for idx_sp in range(len(samples_programa)):
            por_passo = {}
            for n in midi['notes']:
                if n.get('sample_programa_idx') == idx_sp:
                    atual = por_passo.get(n['start_step'])
                    if atual is None or \
                            n['velocity'] > atual['velocity']:
                        por_passo[n['start_step']] = n
            for n in por_passo.values():
                n['mod_pcm'] = True
                n['mod_pcm_idx'] = idx_sp
                n['sample_prioritario'] = True
    colocadas, hits, stats = alocar(midi, infos, perfil=driver)
    if estrito_mp3:
        diss_antes = _auditoria_dissonancia(colocadas)
        colocadas, filtro_info = _filtro_harmonico(colocadas)
        diss_depois = _auditoria_dissonancia(colocadas)
        stats['notas_melodicas_mantidas'] = len(colocadas)
        stats['mantidas_por_funcao'] = dict(Counter(
            c['funcao'] for c in colocadas))
        estrito_resumo = dict(
            fonte_principal=fontes_info['fonte_principal'],
            alinhamento_aplicado=fontes_info['alinhamento_aplicado'],
            extras_aceitas=fontes_info['extras_aceitas'],
            extras_rejeitadas=len(fontes_info['extras_rejeitadas']),
            extras_rejeitadas_lista=fontes_info['extras_rejeitadas'],
            filtro_harmonico=filtro_info,
            dissonancia_antes_do_filtro=diss_antes,
            dissonancia_depois_do_filtro=diss_depois)
    bateria_guia_info = None
    alertas_presenca = None
    offset = 0.0
    if fontes_info and fontes_info.get('alinhamento_aplicado'):
        offset = fontes_info['alinhamento_aplicado'].get(
            'offset_seg', 0.0)
    if guia is not None and estrito_mp3 and not sem_bateria_guia:
        max_step_tmp = max([n['end_step'] for n in midi['notes']]
                           or [64])
        hits, bateria_guia_info = _bateria_do_guia(
            guia, midi, hits, max_step_tmp, driver,
            offset_seg=offset)
        stats['notas_bateria_mantidas'] = len(hits)
        stats['bateria_por_tipo'] = dict(
            Counter(t for _, _, _, t in hits))
        stats['bateria_inferida_do_guia'] = \
            bateria_guia_info['inferidas']
        alertas_presenca = _alertas_presenca(guia, infos)
    # --- refinamento contra o guia (padrão no estrito com guia)
    refinamento_info = None
    ajustes_base = {}
    total_steps_ref = None
    refinar_efetivo = bool(estrito_mp3 and guia is not None
                           and refinar is not False)
    if refinar and not refinar_efetivo:
        raise ErroUso('--refinar exige modo estrito com guia: '
                      '--mp3 guia.mp3 (sem --sem-estrito)')
    if refinar_efetivo:
        num_r, den_r = midi['time_sig']
        steps_compasso_r = max(1, int(round(
            num_r * 4.0 / den_r * 4)))
        estrutura_info, spec = _estrutura_refinamento(
            colocadas, midi, guia, mp3_guia, ffmpeg, offset)
        repeticao_counts = None
        if spec:
            colocadas, hits, repeticao_counts = _aplicar_repeticao(
                colocadas, hits, spec, steps_compasso_r)
            stats['notas_melodicas_mantidas'] = len(colocadas)
            stats['mantidas_por_funcao'] = dict(Counter(
                c['funcao'] for c in colocadas))
            stats['notas_bateria_mantidas'] = len(hits)
            stats['bateria_por_tipo'] = dict(
                Counter(t for _, _, _, t in hits))
        max_step_ref = max(
            [c['end_step'] for c in colocadas]
            + [p + 1 for _, p, _, _ in hits]
            + [n['end_step'] for n in midi['notes']] or [64])
        total_steps_ref = max_step_ref
        hits, dinamica_info = _refinar_dinamica(
            colocadas, hits, guia, midi, offset)
        hits, bateria_ref_info = _refinar_bateria(
            hits, guia, midi, driver, offset, max_step_ref)
        stats['notas_bateria_mantidas'] = len(hits)
        stats['bateria_por_tipo'] = dict(
            Counter(t for _, _, _, t in hits))
        imagem = _imagem_estereo_e_reverb(
            mp3_guia, ffmpeg, guia['_seg_compasso'])
        ajustes_base, espaco_info = _pan_eco_refinamento(
            infos, midi, imagem,
            seg_passo=60.0 / midi['bpm'] / 4)
        refinamento_info = dict(
            aplicado=True,
            estrutura=estrutura_info,
            repeticao_counts=repeticao_counts,
            dinamica=dinamica_info,
            bateria=bateria_ref_info,
            espaco=espaco_info,
            timbre=dict(aplicado=False,
                        nota='iteração de timbre roda na '
                             'montagem DualPCM com exports; '
                             'SMPS recebe estrutura/dinâmica/'
                             'bateria e pan/eco no preview'),
            limites=[
                'mais perto do MP3 medido em estrutura, '
                'dinâmica, bateria e brilho; timbre FM continua '
                'aproximação, não 1:1',
                'sem --vocal, o vocal da gravação vira melodia '
                'FM; com --vocal, a voz separada toca no PCM2',
                'trecho do guia sem prova de repetição não é '
                'inventado (outro/aplausos ficam de fora)'])
    triade = completude_triade(midi, infos, colocadas)
    # --- todos os canais trabalhando: preenchimento musical
    max_step_fill = total_steps_ref or max(
        [c['end_step'] for c in colocadas]
        + [p + 1 for _, p, _, _ in hits]
        + [n['end_step'] for n in midi['notes']] or [64])
    ocupacao_antes = ocupacao_canais(colocadas, hits,
                                     max_step_fill, driver)
    preenchimento_info = dict(aplicado=False,
                              nota='desligado (--sem-preencher)')
    if preencher and driver in ('dualpcm', 'pcm'):
        psg3_nome = PERFIS[driver]['nomes'][PERFIS[driver]
                                            ['psg_lista'][2]]
        grave_guia = False
        if guia is not None:
            grave_guia = any(
                (sec.get('energia_grave_pct') or 0) >= 45
                for sec in guia.get('secoes', []))
        dobra = grave_guia or ocupacao_antes.get(psg3_nome, 0) < 50
        colocadas, preenchimento_info = preencher_canais(
            colocadas, hits, max_step_fill, perfil=driver,
            dobra_baixo=dobra)
        preenchimento_info['dobra_baixo'] = dobra
        preenchimento_info['motivo_dobra_baixo'] = (
            'guia pesado no grave' if grave_guia else
            'PSG3 ocioso (<50%)' if dobra else
            'PSG3 ja ocupado e guia sem grave pesado')
        stats['notas_preenchimento'] = preenchimento_info[
            'notas_criadas']
    ocupacao_depois = ocupacao_canais(colocadas, hits,
                                      max_step_fill, driver)
    canais_info = dict(perfil=driver,
                       descricao=PERFIS[driver]['descricao'],
                       ocupacao_antes_pct=ocupacao_antes,
                       ocupacao_depois_pct=ocupacao_depois,
                       preenchimento=preenchimento_info)
    # --- vocal opcional no PCM2 (--vocal): a voz do guia substitui
    # a melodia FM onde canta; bateria do PCM2 migra p/ o noise
    vocal_info = None
    vocal_chunks = None
    vocal_steps_compasso = None
    if vocal or vocal_stem:
        num_v, den_v = midi['time_sig']
        vocal_steps_compasso = max(1, int(round(
            num_v * 4.0 / den_v * 4)))
        n_compassos_v = max(1, int(math.ceil(
            max_step_fill / vocal_steps_compasso)))
        vocal_chunks, vocal_info = _preparar_vocal(
            mp3_guia, vocal_modelo or MODELO_VOCAL_PADRAO,
            vocal_stem, midi, offset, n_compassos_v,
            vocal_limiar, ffmpeg=ffmpeg)
        colocadas, hits, aplicacao = _aplicar_vocal(
            colocadas, hits, vocal_chunks, vocal_steps_compasso,
            perfil=driver)
        vocal_info.update(aplicacao)
        vocal_info['mix'] = ('banda rebaixada (FM -8, PSG -2, '
                             'noise -1, bateria PCM -6 na coluna) '
                             'p/ a voz sentar na frente')
        stats['notas_melodicas_mantidas'] = len(colocadas)
        stats['mantidas_por_funcao'] = dict(Counter(
            c['funcao'] for c in colocadas))
        stats['notas_bateria_mantidas'] = len(hits)
        stats['bateria_por_tipo'] = dict(
            Counter(t for _, _, _, t in hits))
    if guia is not None:
        mix_info = dict(aplicado=False,
                        nota='sem --mp3-mix o guia é só relatório; '
                             'o arranjo não muda')
        if refinamento_info is not None:
            mix_info = dict(
                aplicado=True, via='refinamento',
                nota='dinâmica do guia aplicada pelo '
                     'refinamento (compasso + onset); --mp3-mix '
                     'não é aplicado de novo p/ não dobrar')
        elif mp3_mix:
            hits, mix_info = aplicar_mp3_mix(colocadas, hits, guia,
                                             midi)
        guia_publico = {k: v for k, v in guia.items()
                        if not k.startswith('_')}
        guia_publico['mp3_mix'] = mix_info
        if bateria_guia_info is not None:
            guia_publico['bateria_do_guia'] = bateria_guia_info
        if alertas_presenca is not None:
            guia_publico['alertas_presenca'] = alertas_presenca
        if refinamento_info is not None:
            guia_publico['refinamento'] = refinamento_info
        guia_publico['limites'] = [
            'guia v1 mede duração, dinâmica (loudness por '
            'compasso/seção) e brilho espectral; timbre por '
            'instrumento a partir do guia exige separar stems e é '
            'fase seguinte',
            'alinhamento assume que guia e MIDI começam juntos e '
            'têm o mesmo andamento',
        ]
        guia_path = os.path.join(dir_saida, 'guia-mp3.json')
        with open(guia_path, 'w', encoding='utf-8') as f:
            json.dump(guia_publico, f, ensure_ascii=False, indent=1)
        guia_resumo = dict(
            arquivo=guia['arquivo'], json='guia-mp3.json',
            duracao_guia_seg=guia['duracao_guia_seg'],
            duracao_midi_seg=guia['duracao_midi_seg'],
            diferenca_seg=guia['diferenca_seg'],
            aviso_duracao_divergente=guia['aviso_duracao_divergente'],
            pico_dbfs=guia['pico_dbfs'], rms_dbfs=guia['rms_dbfs'],
            centroide_medio_hz=guia['centroide_medio_hz'],
            mp3_mix=mix_info)
    if driver == 'smps':
        return _arranjar_smps(entrada, dir_saida, titulo, midi, infos,
                              quant, colocadas, hits, stats, triade,
                              loop, fazer_exports=fazer_exports,
                              amostra_seg=amostra_seg,
                              furnace=furnace, ffmpeg=ffmpeg,
                              guia_resumo=guia_resumo, origem=origem,
                              nome_base=nome_base,
                              fontes_resumo=fontes_resumo,
                              estrito_resumo=estrito_resumo,
                              extras_auditoria=dict(
                                  instrumentos_tradução=
                                  _tradução_instrumentos(
                                      infos, colocadas, driver),
                                  bateria_guia=bateria_guia_info,
                                  alertas_presenca=alertas_presenca,
                                  refinamento=refinamento_info,
                                  canais_alvo=canais_info,
                                  mod=({k: v for k, v in
                                        mod_info.items()
                                        if k not in (
                                            'patches_mod',
                                            'samples_pcm')}
                                       if mod_info else None)),
                              total_steps_override=total_steps_ref,
                              ajustes_preview=ajustes_base or None,
                              auditoria_patches=auditoria_patches)
    max_step = total_steps_ref or max(
        [n['end_step'] for n in midi['notes']] or [64])
    total_steps = int(math.ceil(max_step / 64.0)) * 64
    stem = nome_base or os.path.splitext(
        os.path.basename(entrada))[0]
    if not titulo:
        titulo = '%s (arranjo MD MVP)' % stem.capitalize()
    if driver == 'dualpcm':
        comentario = ('Arranjo automatico MIDI -> Mega Drive '
                      '(DualPCM) gerado pelo MID2MD. Melodia no '
                      'FM1, baixo no FM5, harmonia FM2-4, bateria '
                      'DualPCM (samples TheRealCounterGM), PSG '
                      'apoio. Autor: %s.' % AUTOR)
    else:
        comentario = ('Arranjo automatico MIDI -> Mega Drive '
                      '(PCM mono classico) gerado pelo MID2MD. '
                      'Melodia no FM1, baixo no FM5, harmonia '
                      'FM2-4, bateria num DAC so (samples '
                      'TheRealCounterGM), PSG arpejo/dobra/baixo. '
                      'Autor: %s.' % AUTOR)
    ajustes_finais = dict(ajustes_base)
    ajustes_finais['reforco_pcm'] = bool(reforco_pcm)
    if mod_info is not None:
        ajustes_finais['mod_samples'] = mod_info['samples_pcm']
    if samples_programa:
        ajustes_finais['mod_samples'] = samples_programa
        comentario += (' Fonte .mod: samples traduzidos por '
                       'analise (PCM de verdade, patch FM '
                       'aproximado ou PSG; ver auditoria).')
    if vocal_chunks:
        ajustes_finais['vocal'] = dict(
            chunks=vocal_chunks,
            steps_compasso=vocal_steps_compasso, canal=6)
        vol_funcao_v = dict(ajustes_finais.get('vol_funcao') or {})
        for funcao in VOL_BASE_FM:
            vol_funcao_v[funcao] = vol_funcao_v.get(funcao, 0) - 8
        ajustes_finais['vol_funcao'] = vol_funcao_v
        ajustes_finais['vol_psg_delta'] = int(
            ajustes_finais.get('vol_psg_delta', 0)) - 2
        ajustes_finais['vol_noise_delta'] = int(
            ajustes_finais.get('vol_noise_delta', 0)) - 1
        ajustes_finais['vol_bateria_delta'] = int(
            ajustes_finais.get('vol_bateria_delta', 0)) - 6
        comentario += (' Vocal do guia no PCM2 (Mel-Band '
                       'Roformer, 13.750 Hz) substituindo a '
                       'melodia FM onde há voz.')
    # --- timbre/brilho iterativo contra o guia (DualPCM)
    if refinamento_info is not None and fazer_exports:
        furnace_bin = _achar_ferramenta(
            'furnace', furnace, 'FURNACE_BIN', _candidatos_furnace())
        if furnace_bin:
            try:
                ajustes_finais, timbre_info = _refinar_timbre(
                    colocadas, hits, total_steps, midi, titulo,
                    comentario, guia, mp3_guia, ffmpeg, offset,
                    ajustes_base, furnace_bin, perfil=driver)
                refinamento_info['timbre'] = timbre_info
                # timbre devolve ajustes a partir da base: preserva
                # sample de programa/.mod, vocal e reforço PCM
                if samples_programa:
                    ajustes_finais['mod_samples'] = samples_programa
                elif mod_info is not None:
                    ajustes_finais['mod_samples'] = \
                        mod_info['samples_pcm']
                if vocal_chunks:
                    ajustes_finais['vocal'] = dict(
                        chunks=vocal_chunks,
                        steps_compasso=vocal_steps_compasso, canal=6)
                ajustes_finais['reforco_pcm'] = bool(reforco_pcm)
            except (RuntimeError, ErroUso) as e:
                refinamento_info['timbre'] = dict(
                    aplicado=False,
                    nota='iteração de timbre falhou e foi '
                         'descartada: %s' % e)
        else:
            refinamento_info['timbre'] = dict(
                aplicado=False,
                nota='sem Furnace p/ renderizar e medir; '
                     'estrutura/dinâmica/bateria/pan/eco '
                     'aplicados mesmo assim')
    if preencher and not ajustes_finais.get('pan_por_canal_fonte'):
        # largura estereo por funcao/canal: harmonia aberta,
        # melodia/baixo/bateria no centro
        ajustes_finais.setdefault('pan_por_alvo',
                                  {2: 'esquerda', 3: 'direita'})
    linhas, instrumentos, sample_blocks, mix_info = montar_linhas(
        colocadas, hits, total_steps,
        ajustes=ajustes_finais or None, perfil=driver)
    fur = build_fur(titulo, midi['bpm'], total_steps, linhas,
                    instrumentos, sample_blocks, comentario,
                    perfil=driver)
    base = os.path.join(dir_saida, stem + '-md')
    fur_path = base + '.fur'
    open(fur_path, 'wb').write(fur)

    auditoria = dict(
        ferramenta='MID2MD', driver=driver,
        entrada=(origem['arquivo'] if origem
                 else os.path.basename(entrada)),
        titulo=titulo, autor=AUTOR, sistema=SISTEMA,
        midi=dict(formato=midi['format'], ppq=midi['ppq'],
                  notas_total=len(midi['notes']),
                  bpm_usado=round(midi['bpm'], 2),
                  eventos_de_tempo=[dict(tick=t,
                                         bpm=round(60e6 / us, 2))
                                    for t, us in midi['tempo_events']],
                  compasso='%d/%d' % midi['time_sig'],
                  duracao_seg=round(midi['duration_sec'], 2),
                  pitch_bend_eventos=sum(
                      midi['pitch_bend_count'].values()),
                  pitch_bend_por_canal={str(k): v for k, v in
                                        midi['pitch_bend_count'].items()},
                  pan_por_canal={str(k): v for k, v in
                                 midi['pan_values'].items()},
                  modulacao_eventos=sum(midi['mod_count'].values()),
                  sysex_eventos=midi['sysex_count'],
                  notas_seguradas_por_sustain=midi['sustain_held']),
        canais=[infos[ch] for ch in sorted(infos)],
        quantizacao=quant,
        alocacao=stats,
        triade=triade,
        total_linhas=total_steps,
        orders=total_steps // 64,
        instrumentos_gerados=len(instrumentos),
        instrumentos_tradução=_tradução_instrumentos(
            infos, colocadas, driver),
        mix=mix_info,
        bateria_guia=bateria_guia_info,
        alertas_presenca=alertas_presenca,
        refinamento=refinamento_info,
        canais_alvo=canais_info,
        notas_contadas_no_fur=contar_notas_fur(fur_path),
        vocal=vocal_info,
        notas_esperadas_no_fur=(len(colocadas) + len(hits)
                                + mix_info.get('vocal_notas', 0)
                                + mix_info.get(
                                    'eco_melodia_notas', 0)
                                + sum(v for k, v in mix_info.get(
                                    'reforco_pcm', {}).items()
                                    if k != 'aplicado')),
        limites=[
            'pan do YM2612 é duro (L/centro/R); aplicado no '
            'refinamento contra o guia (harmonia), centro sem '
            'refinamento; PSG é mono',
            'pitch bend contado e reportado, não aplicado no MVP',
            'mudança de tempo: usa o tempo dominante (ver '
            'eventos_de_tempo)',
            'timbre FM de 4 operadores é aproximação do instrumento '
            'GM/XG, não reprodução 1:1',
            'ROM/binário de jogo: use --driver smps (.bin/.asm) ou '
            'o .vgm via XGM2/SGDK; ver docs/compatibilidade.md',
        ])
    if auditoria_patches:
        auditoria['patches_personalizados'] = auditoria_patches
    if mod_info is not None:
        auditoria['mod'] = {k: v for k, v in mod_info.items()
                            if k not in ('patches_mod',
                                         'samples_pcm')}
    if guia_resumo:
        auditoria['guia_mp3'] = guia_resumo
    if fontes_resumo:
        auditoria['fontes'] = fontes_resumo
    if estrito_resumo:
        auditoria['estrito_mp3'] = estrito_resumo
    if origem:
        auditoria['origem'] = origem
    if fazer_exports:
        try:
            saidas, avisos = exportar(fur_path, base, amostra_seg,
                                      furnace=furnace, ffmpeg=ffmpeg)
            auditoria['exports'] = {
                k: dict(arquivo=os.path.basename(v),
                        bytes=os.path.getsize(v))
                for k, v in saidas.items()}
            if avisos:
                auditoria['exports_avisos'] = avisos
            auditoria['wav'] = analisar_wav(saidas['wav'])
        except RuntimeError as e:
            auditoria['exports_erro'] = str(e)
            print('Aviso: %s' % e, file=sys.stderr)
    audit_path = os.path.join(dir_saida, 'auditoria.json')
    with open(audit_path, 'w', encoding='utf-8') as f:
        json.dump(auditoria, f, ensure_ascii=False, indent=1)
    return auditoria, fur_path, audit_path


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog='mid2md',
        description='MID2MD: arranja qualquer .mid ou .mod para o Mega Drive '
                    '(DualPCM/Furnace ou SMPS Sonic 1). Aceita MP3 '
                    'como guia junto do MIDI (--mp3), vocais '
                    'opcionais no PCM2 (--vocal) ou áudio sem MIDI '
                    '(transcrição com Basic Pitch). / MID2MD '
                    'arranges any .mid or .mod for the Mega Drive/Genesis '
                    '(DualPCM/Furnace or Sonic 1 SMPS), optionally '
                    'following an MP3 guide (--mp3), with optional '
                    'vocals on PCM2 (--vocal), or transcribing '
                    'audio without MIDI (Basic Pitch). Full '
                    'documentation in English and Portuguese: '
                    'README.md.',
        epilog='Exemplos / examples:\n'
               '  mid2md musica.mid -o saida\n'
               '  mid2md musica.mid --mp3 guia.mp3 -o saida\n'
               '  mid2md musica.mid --mp3 guia.mp3 --vocal -o saida\n'
               '  mid2md musica.mid --driver smps -o saida\n'
               '  mid2md musica.mp3 -o saida\n'
               '  mid2md musica.mod -o saida',
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('entrada', nargs='+',
                    help='arquivo(s) de entrada: um ou vários '
                         '.mid/.midi da mesma música (seleção por '
                         'pontuação), um .mod (ProTracker, samples '
                         'traduzidos), ou um áudio '
                         '(.mp3/.wav/.ogg/.flac) p/ transcrever')
    ap.add_argument('-o', '--saida', required=True,
                    help='diretório de saída')
    ap.add_argument('--titulo', default=None, help='título no .fur')
    ap.add_argument('--amostra-seg', type=int, default=60,
                    help='duração da amostra MP3 (s)')
    ap.add_argument('--sem-exports', action='store_true',
                    help='gera só .fur/.bin/.asm + auditoria (sem '
                         'Furnace/ffmpeg; sem .wav/.mp3/.flac)')
    ap.add_argument('--driver', choices=sorted(PERFIS),
                    default='dualpcm',
                    help='perfil de driver alvo (padrão: dualpcm)')
    ap.add_argument('--loop', action='store_true',
                    help='SMPS: loop infinito no fim de cada canal '
                         '(padrão: para no fim)')
    ap.add_argument('--mp3', '--guia', dest='mp3', default=None,
                    metavar='GUIA',
                    help='áudio-guia (.mp3/.flac/.wav/.ogg/.m4a) '
                         'junto do MIDI (--guia é alias): '
                         'relatório de duração/dinâmica/brilho em '
                         'guia-mp3.json')
    ap.add_argument('--mp3-mix', action='store_true',
                    help='aplica a dinâmica do guia (--mp3) aos '
                         'volumes por compasso, suave e limitado')
    ap.add_argument('--estrito-mp3', action='store_true',
                    help='modo estrito ao MP3 (JÁ É O PADRÃO com '
                         '--mp3): fonte principal única provada '
                         'contra o guia, alinhamento tom/tempo, '
                         'rejeição de fonte incompatível e filtro '
                         'de encaixe harmônico')
    ap.add_argument('--sem-estrito', action='store_true',
                    help='desliga o modo estrito e volta à mistura '
                         'livre de fontes (NÃO recomendado: foi o '
                         'que gerou melodia fora dos acordes no '
                         'teste real com louvor)')
    ap.add_argument('--midi', action='append', default=[],
                    metavar='EXTRA',
                    help='MIDI extra da mesma música (pode repetir); '
                         'equivale a passar vários posicionais')
    ap.add_argument('--bpm', type=float, default=None,
                    help='andamento de referência (padrão: BPM '
                         'dominante do primeiro MIDI)')
    ap.add_argument('--refinar', action='store_true',
                    help='refinamento contra o MP3 guia (JÁ É O '
                         'PADRÃO no modo estrito com --mp3): '
                         'estrutura DTW/repetição provada, '
                         'dinâmica por nota, bateria contra o '
                         'guia, timbre/brilho iterativo medido, '
                         'pan duro e eco PSG')
    ap.add_argument('--sem-refinar', action='store_true',
                    help='desliga o refinamento contra o guia '
                         '(volta ao comportamento anterior)')
    ap.add_argument('--sem-bateria-guia', action='store_true',
                    help='desliga a bateria do guia MP3 (inferência '
                         'quando o MIDI não tem bateria e reforço '
                         'de volume quando tem); padrão: ligado no '
                         'modo estrito com --mp3')
    ap.add_argument('--sem-preencher', action='store_true',
                    help='desliga o preenchimento musical dos '
                         'canais livres (PSG1 arpejo da triade, '
                         'PSG2 dobra da melodia, PSG3 dobra do '
                         'baixo); padrao: ligado nos perfis '
                         'dualpcm/pcm')
    ap.add_argument('--sem-reforco-pcm', action='store_true',
                    help='desliga o reforco de volume/corpo da '
                         'bateria PCM (saturacao, cauda, coluna no '
                         'teto, camada FM/noise); padrao: ligado')
    ap.add_argument('--separar', action='store_true',
                    help='áudio sem MIDI: separa stems '
                         '(vocal/baixo/bateria/resto, Demucs '
                         'htdemucs) e transcreve cada papel no '
                         'seu lugar. JÁ É O PADRÃO quando o '
                         'separador está instalado; explícito, '
                         'exige o separador (erro claro sem ele)')
    ap.add_argument('--sem-separar', action='store_true',
                    help='áudio sem MIDI: transcreve a mix '
                         'inteira com o Basic Pitch, sem stems '
                         '(rascunho pior: bateria some)')
    ap.add_argument('--separar-modelo', default=None,
                    metavar='MODELO',
                    help='modelo de stems do --separar: nome no '
                         'catálogo do audio-separator ou caminho '
                         'local (padrão: htdemucs.yaml; '
                         'htdemucs_ft.yaml é mais preciso e mais '
                         'lento, htdemucs_6s.yaml separa também '
                         'guitarra e piano)')
    ap.add_argument('--vocal', action='store_true',
                    help='OPCIONAL: separa a voz do guia (--mp3) '
                         'com Mel-Band Roformer e toca a voz de '
                         'verdade no PCM2 do DualPCM, substituindo '
                         'a melodia FM onde há vocal (kick no '
                         'PCM1, snare no noise). Exige --mp3 e '
                         '--driver dualpcm; requer audio-separator '
                         '(ver requirements-vocal.txt). Desligado '
                         'por padrão')
    ap.add_argument('--vocal-modelo', default=None, metavar='MODELO',
                    help='modelo Roformer do --vocal: nome no '
                         'catálogo do audio-separator ou caminho '
                         'de um .ckpt local (padrão: '
                         'vocals_mel_band_roformer.ckpt)')
    ap.add_argument('--vocal-limiar', type=float, default=0.35,
                    metavar='FRACAO',
                    help='compasso conta como "com vocal" se o '
                         'RMS da voz for >= esta fração do compasso '
                         'mais forte (padrão: 0.35)')
    ap.add_argument('--vocal-stem', default=None, metavar='VOZ.WAV',
                    help='usa esta voz já separada em vez de rodar '
                         'o Roformer (implica --vocal)')
    ap.add_argument('--mod-sample', choices=('auto', 'pcm', 'fm'),
                    default='auto',
                    help='entrada .mod: tradutor sample->'
                         'instrumento. auto (padrão) decide por '
                         'sample (percussivo/one-shot -> PCM de '
                         'verdade, sustentado com loop -> patch '
                         'FM aproximado, quadrada -> PSG); pcm '
                         'força sample no PCM; fm força patch FM '
                         '(percussão continua na bateria)')
    ap.add_argument('--patch', action='append', default=[],
                    metavar='ARQUIVO[:NOME]',
                    help='patch personalizado p/ a melodia: '
                         'SysEx DX7 (.syx, banco ou voz), Furnace '
                         '.fui, OPM .opm, TFM .tfi ou DefleMask '
                         '.dmp; seletor opcional :nome ou :numero '
                         '(ex.: banco.syx:E.PIANO 1)')
    ap.add_argument('--patch-familia', action='append', default=[],
                    metavar='FAMILIA=ARQUIVO[:NOME]',
                    help='troca o patch de uma familia/funcao '
                         '(ex.: piano=banco.syx:E.PIANO 1, '
                         'baixo=ripado.tfi, '
                         'cordas_ensemble=banco.syx:STRINGS 1)')
    ap.add_argument('--patches', default=None, metavar='PASTA',
                    help='pasta de patches nomeados pela '
                         'familia/funcao (piano.syx, melodia.tfi, '
                         'baixo.opm...)')
    ap.add_argument('--sample-programa', action='append',
                    default=[], metavar='PROGRAMA=ARQUIVO',
                    help='sample de verdade (.sf2 preset do '
                         'programa, ou .wav) p/ tocar no PCM as '
                         'notas daquele programa GM, no lugar do '
                         'patch FM (ex.: 55=Impact_Hit.sf2 troca '
                         'o Orchestral Hit pelo sample); '
                         'prioridade no PCM, bateria cai p/ '
                         'fallback no mesmo passo')
    ap.add_argument('--furnace', default=None,
                    help='caminho do executável do Furnace '
                         '(exports opcionais)')
    ap.add_argument('--ffmpeg', default=None,
                    help='caminho do executável do ffmpeg '
                         '(exports .mp3/.flac e guia MP3)')
    args = ap.parse_args(argv)
    try:
        entradas = list(args.entrada) + list(args.midi)
        for caminho in entradas:
            if not os.path.exists(caminho):
                raise ErroUso('arquivo de entrada não encontrado: %s'
                              % caminho)
        ext = os.path.splitext(entradas[0])[1].lower()
        origem = None
        nome_base = None
        guia_audio = None
        vocal_stem_efetivo = args.vocal_stem
        bpm_override_efetivo = args.bpm
        entrada_midi = entradas[0]
        entradas_extra = entradas[1:]
        if ext in EXT_AUDIO:
            if entradas_extra:
                raise ErroUso(
                    'áudio sem MIDI aceita um arquivo só; vários '
                    'arquivos são p/ vários .mid da mesma música.')
            if args.mp3:
                raise ErroUso(
                    'a entrada já é áudio (%s); --mp3 guia só faz '
                    'sentido junto de um .mid. Rode sem --mp3, ou '
                    'passe o .mid como entrada e o áudio em --mp3.'
                    % ext)
            if args.mp3_mix:
                raise ErroUso('--mp3-mix precisa de MIDI + --mp3 '
                              'guia; com áudio sozinho não há mix '
                              'p/ ajustar.')
            if args.separar and args.sem_separar:
                raise ErroUso('--separar e --sem-separar são '
                              'opostos; escolha um.')
            if (args.vocal or args.vocal_stem) and \
                    args.driver != 'dualpcm':
                raise ErroUso(
                    '--vocal só no perfil DualPCM (voz no PCM2, '
                    'kick no PCM1); com --driver %s rode sem '
                    '--vocal.' % args.driver)
            nome_base = os.path.splitext(
                os.path.basename(entradas[0]))[0]
            separar = (True if args.separar
                       else False if args.sem_separar else None)
            entrada_midi, origem = transcrever_audio(
                entradas[0], args.saida, separar=separar,
                modelo_stems=args.separar_modelo or
                MODELO_STEMS_PADRAO,
                bpm_override=args.bpm, ffmpeg=args.ffmpeg)
            print('Transcrição: %s -> %s (%d notas). %s'
                  % (origem['arquivo'], origem['transcrito'],
                     origem['notas_transcritas'], origem['aviso']))
            if origem.get('separar'):
                print('Stems: %s (%s%s) | BPM %s (%s) | por stem: '
                      '%s'
                      % (', '.join(origem['stems']),
                         origem['separacao']['metodo'],
                         ', do cache' if origem['separacao']
                         ['do_cache'] else '',
                         origem['bpm_usado'],
                         origem['bpm_info']['fonte'],
                         {k: (v.get('notas_usadas')
                              if isinstance(v, dict) else v)
                          for k, v in
                          origem['detalhes_por_stem'].items()}))
            # --vocal junto do áudio sozinho: a voz vem do stem
            # vocal da separação (Demucs) e substitui a melodia
            # FM transcrita; o próprio áudio vira o guia
            if args.vocal or args.vocal_stem:
                guia_audio = entradas[0]
                if not args.vocal_stem and origem.get('stem_vocal'):
                    vocal_stem_efetivo = origem['stem_vocal']
            # o BPM já foi gravado no transcrito.mid; não aplicar
            # de novo no arranjo (dobraria o andamento)
            bpm_override_efetivo = None
        elif ext in EXT_MIDI or ext in EXT_MOD:
            if ext in EXT_MOD and entradas_extra:
                raise ErroUso(
                    '.mod é fonte única (vários arquivos são p/ '
                    'vários .mid da mesma música).')
            if ext in EXT_MOD and (args.estrito_mp3 or args.refinar):
                raise ErroUso(
                    'modo estrito/refinamento são p/ .mid + guia; '
                    'com .mod o guia (--mp3) entra como '
                    'relatório/--mp3-mix.')
            if ext not in EXT_MOD and args.mod_sample != 'auto':
                raise ErroUso('--mod-sample só faz sentido com '
                              'entrada .mod.')
            for caminho in entradas_extra:
                if os.path.splitext(caminho)[1].lower() not in EXT_MIDI:
                    raise ErroUso(
                        'com vários arquivos, todos devem ser .mid '
                        '(o MP3 guia vai em --mp3): %s' % caminho)
            if args.separar or args.sem_separar or \
                    args.separar_modelo:
                raise ErroUso('--separar/--sem-separar/'
                              '--separar-modelo são só p/ entrada '
                              'em áudio (stems antes de '
                              'transcrever).')
            if args.mp3 and not os.path.exists(args.mp3):
                raise ErroUso('guia não encontrado: %s' % args.mp3)
            if args.mp3 and os.path.splitext(args.mp3)[1].lower() \
                    not in EXT_AUDIO:
                raise ErroUso(
                    'formato de guia não suportado: %s. Use '
                    '.mp3/.flac/.wav/.ogg/.m4a em --mp3/--guia.'
                    % args.mp3)
            if args.mp3_mix and not args.mp3:
                raise ErroUso('--mp3-mix precisa do guia: '
                              '--mp3 guia.mp3 --mp3-mix')
            if args.estrito_mp3 and args.sem_estrito:
                raise ErroUso('--estrito-mp3 e --sem-estrito são '
                              'opostos; escolha um.')
            if args.estrito_mp3 and not args.mp3:
                raise ErroUso('--estrito-mp3 exige o guia: '
                              '--mp3 guia.mp3 --estrito-mp3')
            if args.refinar and args.sem_refinar:
                raise ErroUso('--refinar e --sem-refinar são '
                              'opostos; escolha um.')
            if args.refinar and (not args.mp3 or args.sem_estrito):
                raise ErroUso('--refinar exige o guia no modo '
                              'estrito: --mp3 guia.mp3 (sem '
                              '--sem-estrito)')
            if (args.vocal or args.vocal_stem) and not args.mp3:
                raise ErroUso('--vocal exige o guia com a voz: '
                              '--mp3 guia.mp3 --vocal')
            if (args.vocal or args.vocal_stem) and \
                    args.driver != 'dualpcm':
                raise ErroUso(
                    '--vocal só no perfil DualPCM (voz no PCM2, '
                    'kick no PCM1); com --driver %s rode sem '
                    '--vocal.' % args.driver)
            if args.vocal_stem and not os.path.exists(args.vocal_stem):
                raise ErroUso('--vocal-stem não encontrado: %s'
                              % args.vocal_stem)
        else:
            raise ErroUso(
                'extensão não suportada: %s. Use .mid/.midi, '
                '.mod, ou áudio .mp3/.wav/.ogg/.flac p/ '
                'transcrever.' % ext)
        auditoria, fur_path, audit_path = arranjar(
            entrada_midi, args.saida, titulo=args.titulo,
            amostra_seg=args.amostra_seg,
            fazer_exports=not args.sem_exports, driver=args.driver,
            loop=args.loop, furnace=args.furnace, ffmpeg=args.ffmpeg,
            mp3_guia=args.mp3 or guia_audio,
            mp3_mix=args.mp3_mix,
            nome_base=nome_base, origem=origem,
            entradas_extra=entradas_extra,
            bpm_override=bpm_override_efetivo,
            estrito_mp3=bool(args.mp3 and not args.sem_estrito
                             and ext not in EXT_MOD),
            sem_bateria_guia=args.sem_bateria_guia,
            refinar=(True if args.refinar
                     else False if args.sem_refinar else None),
            preencher=not args.sem_preencher,
            reforco_pcm=not args.sem_reforco_pcm,
            vocal=args.vocal, vocal_modelo=args.vocal_modelo,
            vocal_limiar=args.vocal_limiar,
            vocal_stem=vocal_stem_efetivo,
            patches=dict(patch=args.patch,
                         patch_familia=args.patch_familia,
                         patches=args.patches),
            mod_sample=args.mod_sample,
            sample_programa=args.sample_programa)
    except ErroUso as e:
        print('Erro: %s' % e, file=sys.stderr)
        return 2
    for p in auditoria.get('patches_personalizados', []):
        print('Patch personalizado: %s %s <- %s (%s)'
              % (p['alvo_tipo'], p['alvo'], p['nome'],
                 p['origem']))
    if auditoria.get('mod'):
        m = auditoria['mod']
        print('.mod %s (%s, %d canais tracker, %d patterns): '
              'tradutor sample->instrumento (%s)'
              % (m['titulo'] or '(sem título)', m['assinatura'],
                 m['canais_tracker'], m['patterns'],
                 m['modo_sample']))
        for d in m['decisoes']:
            print('  sample %2d %-16s -> %-11s %s'
                  % (d['sample'], d['nome'][:16], d['decisao'],
                     d['motivo']))
    a = auditoria['alocacao']
    print('Título: %s | BPM %.2f | compasso %s'
          % (auditoria['titulo'], auditoria['midi']['bpm_usado'],
             auditoria['midi']['compasso']))
    for c in auditoria['canais']:
        print('  canal MIDI %2d %-12s %-14s %s'
              % (c['canal'] + 1, c['nome'][:12], c['funcao'],
                 c['motivo']))
    print('Notas melódicas: %d/%d mantidas | bateria: %d/%d'
          % (a['notas_melodicas_mantidas'],
             a['notas_melodicas_entrada'],
             a['notas_bateria_mantidas'], a['notas_bateria_entrada']))
    print('Descartes: %s %s' % (a['descartes'], a['descartes_bateria']))
    t = auditoria['triade']
    print('Tríade completa em tempo forte: %s%% -> %s%% (%d tempos)'
          % (t['triade_completa_antes_pct'],
             t['triade_completa_depois_pct'],
             t['tempos_fortes_avaliados']))
    if 'fontes' in auditoria and 'selecao' in auditoria['fontes']:
        sel = auditoria['fontes']['selecao']
        print('Fontes: %s' % ', '.join(auditoria['fontes']['arquivos']))
        for funcao in ('melodia', 'baixo', 'contramelodia', 'ritmica'):
            if funcao in sel:
                v = sel[funcao]
                print('  %-14s <- %s canal %d (pontuação %.3f)'
                      % (funcao, v['arquivo'], v['canal'],
                         v['pontuacao']))
        print('  harmonia unida: %d trilha(s) | bateria unida: %d '
              'fonte(s) | detalhe em %s'
              % (len(sel.get('harmonia_unida', [])),
                 len(sel.get('bateria_unida', [])),
                 os.path.join(args.saida,
                              auditoria['fontes']['json'])))
    if 'estrito_mp3' in auditoria:
        e = auditoria['estrito_mp3']
        al = e['alinhamento_aplicado']
        print('Modo estrito ao MP3 (padrão com --mp3): fonte '
              'principal %s' % e['fonte_principal'])
        print('  alinhamento: offset %ss, transposição %+d semitons, '
              'escala de tempo %s, BPM resultante %s'
              % (al['offset_seg'], al['transposicao_semitons'],
                 al['escala_tempo'], al['bpm_resultante']))
        for r in e.get('extras_rejeitadas_lista', []):
            print('  REJEITADO %s canal %d (%s): %s'
                  % (r['arquivo'], r['canal'], r['funcao'],
                     r['motivo']))
        f = e['filtro_harmonico']
        print('  filtro harmônico: %d movidas, %d removidas de %d '
              'avaliadas; choque harmonia %s%% -> %s%%, melodia '
              '%s%% -> %s%%'
              % (f['movidas'], f['removidas'],
                 f['notas_harmonia_avaliadas'],
                 e['dissonancia_antes_do_filtro'].get(
                     'harmonia_choque_pct'),
                 e['dissonancia_depois_do_filtro'].get(
                     'harmonia_choque_pct'),
                 e['dissonancia_antes_do_filtro'].get(
                     'melodia_choque_pct'),
                 e['dissonancia_depois_do_filtro'].get(
                     'melodia_choque_pct')))
    if 'guia_mp3' in auditoria:
        g = auditoria['guia_mp3']
        print('Guia MP3: %s | guia %.2fs vs MIDI %.2fs (dif %+.2fs%s) '
              '| pico %s dBFS RMS %s dBFS | centroide médio %s Hz'
              % (g['arquivo'], g['duracao_guia_seg'],
                 g['duracao_midi_seg'], g['diferenca_seg'],
                 ' — AVISO: durações divergem, confira se é a mesma '
                 'música/andamento' if g['aviso_duracao_divergente']
                 else '',
                 g['pico_dbfs'], g['rms_dbfs'],
                 g['centroide_medio_hz']))
        mix = g['mp3_mix']
        if mix.get('aplicado') and mix.get('via') == 'refinamento':
            print('Guia MP3 mix: dinâmica aplicada pelo '
                  'refinamento (ver abaixo)')
        elif mix.get('aplicado'):
            print('Guia MP3 mix: dinâmica aplicada (%d notas com '
                  'volume alterado, fatores %s–%s)'
                  % (mix['notas_com_volume_alterado'],
                     mix['fator_minimo'], mix['fator_maximo']))
        else:
            print('Guia MP3 mix: não aplicado (só relatório; use '
                  '--mp3-mix p/ aplicar a dinâmica)')
        print('Relatório do guia: %s'
              % os.path.join(args.saida, g['json']))
    if auditoria.get('bateria_guia'):
        bg = auditoria['bateria_guia']
        print('Bateria do guia: força %.2f | %s | inferidas: %d %s'
              % (bg['forca_guia'], bg['acao'], bg['inferidas'],
                 bg['inferidas_por_tipo'] or ''))
    for alerta in auditoria.get('alertas_presenca') or []:
        print('Presença (guia x arranjo): %s' % alerta)
    if auditoria.get('vocal'):
        v = auditoria['vocal']
        print('Vocal no PCM2 (%s%s): %d/%d compassos com voz | '
              'melodia FM removida: %d notas (+%d dobras PSG) | '
              'bateria migrada p/ noise: %d hits | sample vocal: '
              '%d bytes a %d Hz'
              % (v['metodo'],
                 ', stem do cache' if v['stem_do_cache'] else '',
                 len(v['compassos_com_vocal']),
                 v['compassos_total'],
                 v['notas_melodia_fm_removidas'],
                 v['dobras_melodia_psg_removidas'],
                 v['bateria_migrada_pcm2_para_noise'],
                 v['sample_vocal_bytes'], v['taxa_hz']))
        af = v.get('alinhamento_fino') or {}
        if af:
            print('  sincronia vocal: offset fino %+.3fs, deriva '
                  '%+.1f ms/min (janelas %s)'
                  % (af.get('offset_fino_seg', 0.0),
                     af.get('deriva_ms_por_min', 0.0),
                     [j['lag_seg'] for j in af.get('janelas', [])]))
    if auditoria.get('refinamento'):
        r = auditoria['refinamento']
        est = r['estrutura']
        print('Refinamento contra o guia (padrão no estrito):')
        print('  estrutura: guia %d compassos x fonte %d | croma '
              '%s%s' % (est['compassos_guia'],
                        est['compassos_fonte'],
                        est['correlacao_croma_antes'],
                        ' -> %s' % est['correlacao_croma_depois']
                        if est.get('correlacao_croma_depois')
                        else ''))
        for t in est['trechos']:
            print('  trecho: %s' % t['acao'])
            if t.get('classificacao'):
                print('    %s' % t['classificacao'])
        d = r['dinamica']
        print('  dinâmica: correlação com o guia %s -> %s '
              '(%s notas alteradas)'
              % (d['correlacao_dinamica_antes'],
                 d['correlacao_dinamica_depois'],
                 sum(d['notas_alteradas'].values())))
        b = r['bateria']
        print('  bateria: adicionados %s, rebaixados %s | '
              'snare recall %s -> %s'
              % (b['adicionados'] or 0, b['rebaixados'] or 0,
                 b['metricas_antes']['snare']['recall'],
                 b['metricas_depois']['snare']['recall']))
        esp = r['espaco']
        print('  espaço: largura do guia %s, cauda %s | pan %s '
              '| eco %s'
              % (esp['imagem_guia']['largura_estereo'],
                 esp['imagem_guia']['cauda_reverb'],
                 esp['pan_aplicado'] or 'não',
                 'sim' if esp['eco_melodia'] else 'não'))
        tim = r.get('timbre') or {}
        if tim.get('aplicado'):
            print('  timbre: distância espectral %s -> %s em %d '
                  'iteração(ões), ajustes %s'
                  % (tim['distancia_antes'], tim['distancia_depois'],
                     len(tim['iteracoes']),
                     tim['ajustes_escolhidos']))
        else:
            print('  timbre: %s' % tim.get('nota'))
    if 'wav' in auditoria:
        w = auditoria['wav']
        print('WAV: %.2fs (MIDI %.2fs) pico %s dBFS RMS %s dBFS'
              % (w['duracao_seg'], auditoria['midi']['duracao_seg'],
                 w['pico_dbfs'], w['rms_dbfs']))
    if 'exports' in auditoria:
        print('Exports: %s' % ', '.join(
            sorted(v['arquivo']
                   for v in auditoria['exports'].values())))
    print('Arquivo principal: %s' % fur_path)
    if args.driver == 'smps':
        print('ASM SMPS2ASM: %s'
              % os.path.join(args.saida,
                             auditoria['arquivos']['asm']))
        t = auditoria['smps']['tempo']
        print('SMPS: divider %d, tempo %d, %d unid/semicolcheia, '
              'BPM resultante %.2f (erro %s%%), %d bytes'
              % (t['divider'], t['tempo_principal'],
                 t['unidades_por_semicolcheia'], t['bpm_resultante'],
                 t['erro_pct'], auditoria['smps']['bytes_total']))
    print('Auditoria: %s' % audit_path)
    return 0


if __name__ == '__main__':
    sys.exit(main())
