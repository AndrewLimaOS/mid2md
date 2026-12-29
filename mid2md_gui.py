#!/usr/bin/env python3
"""MID2MD GUI (Qt/PySide6) — Windows, Linux e macOS.

Arraste arquivos .mid/.mod/áudio, escolha driver/guia/vocal/patches e
converta sem terminal. A conversão roda o próprio mid2md.py em processo
separado (QProcess), então o log é o mesmo da CLI e a auditoria.json
fica na pasta de saída.

Uso:  python mid2md_gui.py [arquivos...]
Requer: pip install PySide6   (a CLI continua só com a stdlib)
"""
import os
import sys

if '--cli' in sys.argv:  # executável congelado (PyInstaller) reusado como CLI
    sys.argv.remove('--cli')
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import mid2md
    sys.exit(mid2md.main(sys.argv[1:]))

from PySide6.QtCore import QProcess, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox,
                               QFileDialog, QFormLayout, QGroupBox,
                               QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QMainWindow, QMessageBox, QPushButton,
                               QPlainTextEdit, QVBoxLayout, QWidget)

AQUI = os.path.dirname(os.path.abspath(__file__))
EXTS = ('.mid', '.midi', '.mod', '.mp3', '.flac', '.wav', '.ogg', '.m4a')


class Janela(QMainWindow):
    def __init__(self, arquivos=()):
        super().__init__()
        self.setWindowTitle('MID2MD — MIDI para Mega Drive')
        self.resize(760, 640)
        self.setAcceptDrops(True)
        self.proc = None
        self.saida = ''

        central = QWidget()
        lay = QVBoxLayout(central)

        lay.addWidget(QLabel('Arraste arquivos .mid/.mod/áudio para cá, '
                             'ou adicione:'))
        self.lista = QListWidget()
        lay.addWidget(self.lista)
        botoes = QHBoxLayout()
        for texto, fn in (('Adicionar arquivos…', self.adicionar),
                          ('Remover selecionado', self.remover),
                          ('Limpar', self.lista.clear)):
            b = QPushButton(texto)
            b.clicked.connect(fn)
            botoes.addWidget(b)
        lay.addLayout(botoes)

        opcoes = QGroupBox('Opções')
        form = QFormLayout(opcoes)
        self.driver = QComboBox()
        self.driver.addItems(['dualpcm', 'pcm', 'smps'])
        form.addRow('Driver:', self.driver)
        self.guia = self._campo_arquivo(form, 'Áudio-guia MP3/FLAC (opcional):',
                                        'Áudio (*.mp3 *.flac *.wav *.ogg *.m4a)')
        self.vocal = QCheckBox('Vocal no DualPCM (opcional, exige guia)')
        form.addRow('', self.vocal)
        self.patches = self._campo_arquivo(form, 'Pasta de patches (opcional):',
                                           '', pasta=True)
        self.titulo = QLineEdit()
        form.addRow('Título (opcional):', self.titulo)
        self.saida_edit = self._campo_arquivo(form, 'Pasta de saída:', '',
                                              pasta=True)
        lay.addWidget(opcoes)

        acoes = QHBoxLayout()
        self.converter = QPushButton('Converter')
        self.converter.clicked.connect(self.rodar)
        acoes.addWidget(self.converter)
        self.abrir = QPushButton('Abrir pasta de saída')
        self.abrir.setEnabled(False)
        self.abrir.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(self.saida)))
        acoes.addWidget(self.abrir)
        lay.addLayout(acoes)

        self.log = QPlainTextEdit(readOnly=True)
        lay.addWidget(self.log)
        self.setCentralWidget(central)
        for a in arquivos:
            self._por(a)

    def _campo_arquivo(self, form, rotulo, filtro, pasta=False):
        edit = QLineEdit()
        linha = QHBoxLayout()
        linha.addWidget(edit)
        b = QPushButton('…')
        def escolher():
            if pasta:
                caminho = QFileDialog.getExistingDirectory(self, rotulo)
            else:
                caminho, _ = QFileDialog.getOpenFileName(self, rotulo, '',
                                                         filtro)
            if caminho:
                edit.setText(caminho)
        b.clicked.connect(escolher)
        linha.addWidget(b)
        form.addRow(rotulo, linha)
        return edit

    def _por(self, caminho):
        if caminho.lower().endswith(EXTS) and \
                not self.lista.findItems(caminho, Qt.MatchFlag.MatchExactly):
            self.lista.addItem(caminho)

    def adicionar(self):
        caminhos, _ = QFileDialog.getOpenFileNames(
            self, 'Arquivos de entrada', '',
            'MIDI/MOD/áudio (*.mid *.midi *.mod *.mp3 *.flac *.wav *.ogg *.m4a)')
        for c in caminhos:
            self._por(c)

    def remover(self):
        for item in self.lista.selectedItems():
            self.lista.takeItem(self.lista.row(item))

    def dragEnterEvent(self, evento):
        if evento.mimeData().hasUrls():
            evento.acceptProposedAction()

    def dropEvent(self, evento):
        for url in evento.mimeData().urls():
            self._por(url.toLocalFile())

    def argumentos(self):
        entradas = [self.lista.item(i).text()
                    for i in range(self.lista.count())]
        if not entradas:
            return None
        self.saida = self.saida_edit.text().strip() or os.path.join(
            os.path.dirname(entradas[0]),
            os.path.splitext(os.path.basename(entradas[0]))[0] + '-mid2md')
        args = entradas + ['-o', self.saida,
                           '--driver', self.driver.currentText()]
        if self.guia.text().strip():
            args += ['--mp3', self.guia.text().strip()]
        if self.vocal.isChecked():
            args.append('--vocal')
        if self.patches.text().strip():
            args += ['--patches', self.patches.text().strip()]
        if self.titulo.text().strip():
            args += ['--titulo', self.titulo.text().strip()]
        return args

    def rodar(self):
        args = self.argumentos()
        if args is None:
            QMessageBox.warning(self, 'MID2MD', 'Adicione ao menos um arquivo.')
            return
        self.log.clear()
        self.converter.setEnabled(False)
        self.abrir.setEnabled(False)
        self.proc = QProcess(self)
        self.proc.setProcessChannelMode(
            QProcess.ProcessChannelMode.MergedChannels)
        self.proc.readyReadStandardOutput.connect(self._ler_log)
        self.proc.finished.connect(self._terminou)
        if getattr(sys, 'frozen', False):
            programa, prefixo = sys.executable, ['--cli']
        else:
            programa = sys.executable
            prefixo = [os.path.join(AQUI, 'mid2md.py')]
        self.log.appendPlainText('$ ' + ' '.join([programa] + prefixo + args))
        self.proc.start(programa, prefixo + args)

    def _ler_log(self):
        dados = bytes(self.proc.readAllStandardOutput()).decode(
            'utf-8', 'replace')
        self.log.insertPlainText(dados)
        self.log.verticalScrollBar().setValue(
            self.log.verticalScrollBar().maximum())

    def _terminou(self, codigo, _status):
        self.converter.setEnabled(True)
        auditoria = os.path.join(self.saida, 'auditoria.json')
        if codigo == 0 and os.path.isfile(auditoria):
            with open(auditoria, encoding='utf-8') as f:
                self.log.appendPlainText('\n--- auditoria.json ---\n' + f.read())
        self.log.appendPlainText(
            f'\n{"Pronto" if codigo == 0 else "Falhou"} (código {codigo}). '
            f'Saída: {self.saida}')
        self.abrir.setEnabled(os.path.isdir(self.saida))


def main(argv=None):
    app = QApplication(sys.argv if argv is None else argv)
    janela = Janela([a for a in app.arguments()[1:] if os.path.isfile(a)])
    janela.show()
    return app.exec()


if __name__ == '__main__':
    sys.exit(main())
