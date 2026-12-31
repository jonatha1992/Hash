import os
import subprocess
import sys
from pathlib import Path

from django.test import SimpleTestCase


class SettingsTests(SimpleTestCase):
    def test_configuracion_segura_por_defecto(self):
        casos = (
            ({}, False),
            ({'SECRET_KEY': 'clave-exclusiva-de-esta-prueba'}, False),
            ({'DEBUG': 'True'}, True),
        )
        for variables, debug in casos:
            with self.subTest(variables=list(variables)):
                entorno = {k: v for k, v in os.environ.items() if k not in {'DEBUG', 'SECRET_KEY'}}
                entorno.update(variables, DJANGO_SETTINGS_MODULE='hash_project.settings')
                resultado = subprocess.run(
                    [sys.executable, '-c',
                     'import decouple; decouple.config = decouple.Config(decouple.RepositoryEmpty()); '
                     'import django; django.setup(); '
                     'from django.conf import settings; print(settings.DEBUG)'],
                    cwd=Path(__file__).resolve().parent.parent,
                    env=entorno, capture_output=True, text=True, encoding='utf-8', timeout=15,
                )
                if variables:
                    self.assertEqual(resultado.returncode, 0, resultado.stderr)
                    self.assertEqual(resultado.stdout.strip(), str(debug))
                else:
                    self.assertNotEqual(resultado.returncode, 0)
                    self.assertIn('ImproperlyConfigured: Definí la variable de entorno SECRET_KEY', resultado.stderr)

    def test_la_base_se_puede_guardar_fuera_del_codigo(self):
        entorno = {**os.environ, 'DEBUG': 'True', 'DATABASE_PATH': '/app/datos/db.sqlite3',
                   'DJANGO_SETTINGS_MODULE': 'hash_project.settings'}
        resultado = subprocess.run(
            [sys.executable, '-c', 'from django.conf import settings; print(settings.DATABASES["default"]["NAME"])'],
            cwd=Path(__file__).resolve().parent.parent,
            env=entorno, capture_output=True, text=True, encoding='utf-8', timeout=15,
        )
        self.assertEqual(resultado.returncode, 0, resultado.stderr)
        self.assertEqual(resultado.stdout.strip(), '/app/datos/db.sqlite3')
