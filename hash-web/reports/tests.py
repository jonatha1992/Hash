from datetime import datetime, timezone
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from core.models import Archivo, Destino, FormularioCustodia, FormularioHash, Jerarquia, Oficial


class ReportesTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.fecha = datetime(2026, 1, 2, 16, 22, tzinfo=timezone.utc)
        cls.usuario = User.objects.create_user(username='reportes')
        jerarquia = Jerarquia.objects.create(nombre='Jerarquía', abreviatura='J')
        destino = Destino.objects.create(nombre='Destino')
        entrega = Oficial.objects.create(legajo='1', nombre='Entrega', jerarquia=jerarquia, destino=destino)
        recibe = Oficial.objects.create(legajo='2', nombre='Recibe', jerarquia=jerarquia, destino=destino)
        cls.formulario = FormularioHash.objects.create(
            nro_hash=1, procedimiento='Prueba', oficial_entrega=entrega, oficial_recibe=recibe,
        )
        cls.parte_uno = '0123456789abcdef' * 2
        cls.parte_dos = 'fedcba9876543210' * 2
        Archivo.objects.create(
            formulario=cls.formulario, nro_orden=1, nombre='prueba.txt', extension='txt',
            peso=1, hash_sha256=cls.parte_uno + cls.parte_dos,
        )
        FormularioHash.objects.filter(pk=cls.formulario.pk).update(fecha_creacion=cls.fecha)
        cls.custodia = FormularioCustodia.objects.create(
            nro_hash=cls.formulario, caratula='Prueba', fecha_hora_incidente=cls.fecha,
        )
        FormularioCustodia.objects.filter(pk=cls.custodia.pk).update(fecha_hora_custodia=cls.fecha)

    def setUp(self):
        self.client.force_login(self.usuario)

    @patch('reportlab.rl_config.pageCompression', 0)
    def test_acta_hash_imprime_sha256_completo_y_hora_local(self):
        respuesta = self.client.get(reverse('reports:reporte_hash', args=[self.formulario.pk]))
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta['Content-Type'], 'application/pdf')
        self.assertRegex(
            respuesta.content,
            rb'\(' + self.parte_uno.encode() + rb'\) Tj T\* ET\n'
            rb'BT 1 0 0 1 \S+ \S+ Tm \(' + self.parte_dos.encode() + rb'\) Tj',
        )
        self.assertIn(b'(02/01/2026 13:22:00) Tj', respuesta.content)
        self.assertNotIn(b'16:22:00', respuesta.content)

    @patch('reportlab.rl_config.pageCompression', 0)
    def test_acta_hash_no_parte_las_firmas_entre_hojas(self):
        for orden in range(2, 14):
            Archivo.objects.create(
                formulario=self.formulario, nro_orden=orden, nombre=f'{orden}.txt', extension='txt',
                peso=1, hash_sha256=f'{orden:064x}',
            )
            with self.subTest(archivos=orden):
                respuesta = self.client.get(reverse('reports:reporte_hash', args=[self.formulario.pk]))
                hojas = [h for h in respuesta.content.split(b'endstream') if b'(FIRMAS) Tj' in h]
                self.assertEqual(len(hojas), 1)
                self.assertIn(b'(RECIBE) Tj', hojas[0])

    @patch('reportlab.rl_config.pageCompression', 0)
    def test_acta_custodia_imprime_ambas_fechas_en_hora_local(self):
        respuesta = self.client.get(reverse('reports:reporte_custodia', args=[self.custodia.pk]))
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.content.count(b'(02/01/2026 13:22:00) Tj'), 2)
        self.assertNotIn(b'16:22:00', respuesta.content)
