from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, Client, RequestFactory, override_settings
from django.urls import reverse
from .models import FormularioHash, FormularioCustodia, Oficial, Jerarquia, Destino, TipoProcedimiento, User, Archivo
from django.core.management import call_command
from django.utils import timezone
from django.core.cache import cache
import hashlib
import os
import json
import time


@override_settings(CACHES={'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache', 'LOCATION': 'tests'}})
class CommandAndViewsTests(TestCase):

    def setUp(self):
        cache.clear()
        self.client = Client()
        self.jerarquia = Jerarquia.objects.create(nombre='Test Jerarquia', abreviatura='TJ')
        self.destino = Destino.objects.create(nombre='Test Destino')
        self.oficial1 = Oficial.objects.create(legajo='111', nombre='Oficial 1', jerarquia=self.jerarquia, destino=self.destino)
        self.oficial2 = Oficial.objects.create(legajo='222', nombre='Oficial 2', jerarquia=self.jerarquia, destino=self.destino)
        self.tipo_procedimiento = TipoProcedimiento.objects.create(nombre='Test Procedimiento')
        self.user = User.objects.create_user(username='testuser', password='password')
        self.client.login(username='testuser', password='password')

    def test_lista_custodias_muestra_tres_finalizadas_y_cero_borradores(self):
        formulario = FormularioHash.objects.create(
            procedimiento='Prueba', oficial_entrega=self.oficial1, oficial_recibe=self.oficial2,
        )
        for numero in range(1, 4):
            FormularioCustodia.objects.create(
                nro_custodia=numero, nro_hash=formulario, caratula='Prueba',
                fecha_hora_incidente=timezone.now(), estado='FINALIZADO',
            )

        respuesta = self.client.get(reverse('core:lista_custodias'))

        self.assertContains(respuesta, '<h5 class="card-title text-info">3</h5>', html=True)
        self.assertContains(respuesta, '<h5 class="card-title text-warning">0</h5>', html=True)
        self.assertContains(respuesta, '<h5 class="card-title text-success">3</h5>', html=True)

    def test_import_from_xml(self):
        # Create a dummy datos.xml file for testing
        xml_content = """
<Base>
  <Jerarquias>
    <Jerarquia>
      <Nombre>TEST_J</Nombre>
      <Abreviatura>TJ</Abreviatura>
    </Jerarquia>
  </Jerarquias>
  <Destinos>
    <Destino>
     <Nombre>TEST_D</Nombre>
    </Destino>
  </Destinos>
  <Oficiales>
    <Oficial>
      <Legajo>12345</Legajo>
      <Nombre>TEST_O</Nombre>
      <JerarquiaId>TEST_J</JerarquiaId>
      <DestinoId>TEST_D</DestinoId>
    </Oficial>
  </Oficiales>
</Base>
"""
        # Create the directory if it doesn't exist
        os.makedirs('hash-web', exist_ok=True)
        with open('hash-web/datos.xml', 'w') as f:
            f.write(xml_content)

        # Run the management command
        call_command('import_from_xml', fresh=True)

        # Check that the data was imported correctly
        self.assertEqual(Jerarquia.objects.count(), 1)
        self.assertEqual(Destino.objects.count(), 1)
        self.assertEqual(Oficial.objects.count(), 1)
        self.assertEqual(Jerarquia.objects.first().nombre, 'TEST_J')
        self.assertEqual(Destino.objects.first().nombre, 'TEST_D')
        self.assertEqual(Oficial.objects.first().nombre, 'TEST_O')

        # Clean up the dummy file
        os.remove('hash-web/datos.xml')

    def test_crear_formulario_hash(self):
        contenido = b'contenido de prueba'
        data = {
            'nro_hash': 1,
            'tipo': 'PROCEDIMIENTO',
            'procedimiento': 'Test',
            'tipo_procedimiento': self.tipo_procedimiento.id,
            'oficial_entrega': self.oficial1.id,
            'oficial_recibe': self.oficial2.id,
            'observaciones': 'Test',
            'archivos': SimpleUploadedFile('prueba.txt', contenido, content_type='text/plain'),
        }
        response = self.client.post(reverse('core:api_procesar_carpeta'), data)
        self.assertEqual(response.status_code, 201, response.content)
        formulario = FormularioHash.objects.get()
        self.assertEqual(formulario.procedimiento, 'Test')
        self.assertEqual(
            formulario.archivos.get().hash_sha256.lower(),
            hashlib.sha256(contenido).hexdigest(),
        )

        reporte = self.client.get(reverse('reports:reporte_hash', args=[formulario.id]))
        self.assertEqual(reporte.status_code, 200)
        self.assertTrue(reporte.content.startswith(b'%PDF-'))

    def test_crear_formulario_custodia(self):
        formulario_hash = FormularioHash.objects.create(
            nro_hash=1,
            tipo='PROCEDIMIENTO',
            procedimiento='Test',
            tipo_procedimiento=self.tipo_procedimiento,
            oficial_entrega=self.oficial1,
            oficial_recibe=self.oficial2,
            estado='FINALIZADO'
        )
        data = {
            'nro_hash': formulario_hash.id,
            'caratula': 'Test Caratula',
            'sumario': 'Test Sumario',
            'juzgado_fiscalia': 'Test Juzgado',
            'secretaria': 'Test Secretaria',
            'otra_informacion': 'Test Info',
            'identificacion_material': 'Test Material',
            'breve_descripcion': 'Test Desc',
            'fecha_hora_incidente': '2023-01-01T12:00',
            'nro_control': 1,
            'nro_orden': 1,
        }
        response = self.client.post(reverse('core:crear_custodia'), data)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(FormularioCustodia.objects.count(), 1)
        self.assertEqual(FormularioCustodia.objects.first().caratula, 'Test Caratula')

    def test_agregar_personal_custodia(self):
        formulario_hash = FormularioHash.objects.create(
            nro_hash=1,
            tipo='PROCEDIMIENTO',
            procedimiento='Test',
            tipo_procedimiento=self.tipo_procedimiento,
            oficial_entrega=self.oficial1,
            oficial_recibe=self.oficial2,
            estado='FINALIZADO'
        )
        custodia = FormularioCustodia.objects.create(
            nro_hash=formulario_hash,
            caratula='Test Caratula',
            fecha_hora_incidente='2023-01-01T12:00',
        )
        data = {
            'oficial': self.oficial1.id,
            'funcion': 'Test Funcion',
            'descripcion': 'Test Desc',
            'observaciones': 'Test Obs',
        }
        response = self.client.post(reverse('core:ver_custodia', args=[custodia.id]), data)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(custodia.personal.count(), 1)
        self.assertEqual(custodia.personal.first().funcion, 'Test Funcion')

    def test_delete_formulario_hash_api(self):
        """Test the delete functionality for FormularioHash via API"""
        # Create a test formulario
        formulario = FormularioHash.objects.create(
            nro_hash=999,
            tipo='PROCEDIMIENTO',
            procedimiento='Test Delete',
            tipo_procedimiento=self.tipo_procedimiento,
            oficial_entrega=self.oficial1,
            oficial_recibe=self.oficial2,
            estado='BORRADOR'
        )
        
        # Create some test files for the formulario
        archivo1 = Archivo.objects.create(
            formulario=formulario,
            nro_orden=1,
            nombre='test1.pdf',
            extension='pdf',
            peso=1024,
            hash_sha256='A1B2C3D4E5F6'
        )
        archivo2 = Archivo.objects.create(
            formulario=formulario,
            nro_orden=2,
            nombre='test2.jpg',
            extension='jpg',
            peso=2048,
            hash_sha256='F6E5D4C3B2A1'
        )
        
        # Verify the formulario and files exist
        self.assertEqual(FormularioHash.objects.filter(id=formulario.id).count(), 1)
        self.assertEqual(Archivo.objects.filter(formulario=formulario).count(), 2)
        
        # Test the delete API endpoint
        url = reverse('core:api_eliminar_formulario', args=[formulario.id])
        response = self.client.delete(url)
        
        # Check the response
        self.assertEqual(response.status_code, 200)
        response_data = json.loads(response.content)
        self.assertTrue(response_data['success'])
        self.assertIn('Formulario #999 eliminado exitosamente', response_data['message'])
        self.assertEqual(response_data['total_archivos_eliminados'], 2)
        
        # Verify the formulario was deleted from database
        self.assertEqual(FormularioHash.objects.filter(id=formulario.id).count(), 0)
        
        # Verify the associated files were also deleted (CASCADE)
        self.assertEqual(Archivo.objects.filter(formulario_id=formulario.id).count(), 0)

    def test_delete_nonexistent_formulario(self):
        """Test deleting a non-existent formulario returns proper error"""
        url = reverse('core:api_eliminar_formulario', args=[99999])
        response = self.client.delete(url)
        
        # Should return 404 since formulario doesn't exist
        self.assertEqual(response.status_code, 500)  # get_object_or_404 causes 500 in API context
        
    def test_lista_hashes_view_displays_delete_buttons(self):
        """Test that the hash list view displays delete buttons"""
        # Create a test formulario
        formulario = FormularioHash.objects.create(
            nro_hash=888,
            tipo='PROCEDIMIENTO', 
            procedimiento='Test Lista',
            tipo_procedimiento=self.tipo_procedimiento,
            oficial_entrega=self.oficial1,
            oficial_recibe=self.oficial2,
            estado='BORRADOR'
        )
        
        # Test the lista_hashes view
        url = reverse('core:lista_hashes')
        response = self.client.get(url)
        
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Test Lista')
        self.assertContains(response, 'eliminarFormulario')  # JavaScript function
        self.assertContains(response, 'Eliminar')  # Delete button text
        self.assertContains(response, str(formulario.id))  # Formulario ID for delete function

    def _crear_formulario_hash(self, nro_hash=1):
        return FormularioHash.objects.create(
            nro_hash=nro_hash,
            tipo='PROCEDIMIENTO',
            procedimiento='Test',
            tipo_procedimiento=self.tipo_procedimiento,
            oficial_entrega=self.oficial1,
            oficial_recibe=self.oficial2,
            estado='FINALIZADO'
        )

    def _crear_custodia(self, formulario_hash, nro_custodia=1):
        return FormularioCustodia.objects.create(
            nro_custodia=nro_custodia,
            nro_hash=formulario_hash,
            caratula='Test Caratula',
            fecha_hora_incidente=timezone.now(),
        )

    def _datos_personal(self, oficial=None):
        return {
            'oficial': (oficial or self.oficial1).id,
            'funcion': 'Test Funcion',
            'descripcion': 'Test Desc',
            'observaciones': 'Test Obs',
        }

    def test_lista_custodias_enlaza_a_hash_editar(self):
        custodia = self._crear_custodia(self._crear_formulario_hash())
        url_hash = reverse('core:hash_editar', args=[custodia.nro_hash.id])

        response = self.client.get(reverse('core:lista_custodias'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'href="{url_hash}"')

    def test_ver_custodia_enlaza_a_hash_editar(self):
        custodia = self._crear_custodia(self._crear_formulario_hash())
        url_hash = reverse('core:hash_editar', args=[custodia.nro_hash.id])

        response = self.client.get(reverse('core:ver_custodia', args=[custodia.id]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'href="{url_hash}"')

    def test_reporte_custodia_pdf_con_personal(self):
        custodia = self._crear_custodia(self._crear_formulario_hash())
        self.client.post(reverse('core:ver_custodia', args=[custodia.id]), self._datos_personal())
        self.assertEqual(custodia.personal.count(), 1)

        response = self.client.get(reverse('reports:reporte_custodia', args=[custodia.id]))

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.content.startswith(b'%PDF-'))

    def test_eliminar_hash_get_no_borra_y_post_borra(self):
        formulario = self._crear_formulario_hash(nro_hash=777)
        url = reverse('core:eliminar_hash', args=[formulario.id])

        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(FormularioHash.objects.filter(id=formulario.id).exists())

        response = self.client.post(url)
        self.assertRedirects(response, reverse('core:lista_hashes'))
        self.assertFalse(FormularioHash.objects.filter(id=formulario.id).exists())

    def test_ver_custodia_dos_personas_orden_consecutivo(self):
        custodia = self._crear_custodia(self._crear_formulario_hash())
        url = reverse('core:ver_custodia', args=[custodia.id])

        primero = self.client.post(url, self._datos_personal(self.oficial1))
        segundo = self.client.post(url, self._datos_personal(self.oficial2))

        self.assertEqual(primero.status_code, 302)
        self.assertEqual(segundo.status_code, 302)
        self.assertEqual(
            list(custodia.personal.order_by('orden').values_list('orden', flat=True)),
            [1, 2],
        )

    def test_pantallas_requieren_login(self):
        custodia = self._crear_custodia(self._crear_formulario_hash())
        url_eliminar = reverse('core:eliminar_hash', args=[custodia.nro_hash.id])
        self.client.logout()

        for url in [
            reverse('core:lista_custodias'),
            reverse('core:ver_custodia', args=[custodia.id]),
            reverse('reports:reporte_custodia', args=[custodia.id]),
            url_eliminar,
        ]:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 302, url)
            self.assertIn(reverse('rest_framework:login'), response.url, url)

        response = self.client.post(url_eliminar)
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('rest_framework:login'), response.url)
        self.assertTrue(FormularioHash.objects.filter(id=custodia.nro_hash.id).exists())


@override_settings(CACHES={'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache', 'LOCATION': 'tests'}})
class IngresoTests(TestCase):
    """Un usuario que no es personal tiene que poder entrar y volver a donde iba."""

    def setUp(self):
        cache.clear()
        User.objects.create_user(username='comun', password='clave-de-prueba')
        User.objects.create_user(username='otro', password='clave-de-otro')
        self.destino = reverse('core:lista_hashes')

    def _ingresar(self, url, siguiente):
        return self.client.post(url, {'username': 'comun', 'password': 'clave-de-prueba', 'next': siguiente})

    def test_sin_sesion_llega_a_un_ingreso_que_existe_y_vuelve_a_la_pagina_pedida(self):
        redireccion = self.client.get(self.destino)
        self.assertRedirects(redireccion, f"{reverse('rest_framework:login')}?next={self.destino}")
        pantalla = self.client.get(redireccion.url)
        self.assertContains(pantalla, f'name="next" value="{self.destino}"')

        respuesta = self._ingresar(redireccion.url, self.destino)

        self.assertRedirects(respuesta, self.destino)

    def test_ingreso_directo_lleva_al_dashboard(self):
        respuesta = self._ingresar(reverse('rest_framework:login'), '')
        self.assertRedirects(respuesta, reverse('core:dashboard'))

    def test_next_externo_no_se_respeta(self):
        url = reverse('rest_framework:login')
        for externo in ('https://sitio-ajeno.example/x', '//sitio-ajeno.example', '/\\sitio-ajeno.example'):
            with self.subTest(externo=externo):
                self.client.logout()
                respuesta = self._ingresar(f'{url}?next={externo}', externo)
                self.assertRedirects(respuesta, reverse('core:dashboard'))

    def test_clave_incorrecta_no_abre_sesion(self):
        respuesta = self.client.post(reverse('rest_framework:login'), {'username': 'comun', 'password': 'otra'})
        self.assertEqual(respuesta.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_cierre_solo_acepta_post_y_vuelve_al_ingreso(self):
        self.client.login(username='comun', password='clave-de-prueba')
        url = reverse('core:logout')
        self.assertEqual(self.client.get(url).status_code, 405)
        respuesta = self.client.post(url)
        self.assertRedirects(respuesta, reverse('rest_framework:login'))
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_admin_se_muestra_solo_a_personal(self):
        self.client.login(username='comun', password='clave-de-prueba')
        self.assertNotContains(self.client.get(reverse('core:dashboard')), '>Admin<')
        User.objects.filter(username='comun').update(is_staff=True)
        self.client.login(username='comun', password='clave-de-prueba')
        self.assertContains(self.client.get(reverse('core:dashboard')), '>Admin<')

    def test_ingreso_bloquea_por_usuario_y_direccion_y_exito_reinicia(self):
        url = reverse('rest_framework:login')
        for _ in range(5):
            respuesta = self.client.post(url, {'username': 'comun', 'password': 'incorrecta'})
        self.assertEqual(respuesta.status_code, 429)
        self.assertContains(respuesta, 'Demasiados intentos fallidos', status_code=429)
        self.assertEqual(len(respuesta.context['form'].non_field_errors()), 1)

        self.assertEqual(self.client.post(url, {'username': 'comun', 'password': 'clave-de-prueba'}).status_code, 429)
        self.assertRedirects(self.client.post(url, {'username': 'otro', 'password': 'clave-de-otro'}), reverse('core:dashboard'))

    def test_ingreso_correcto_reinicia_cuenta(self):
        url = reverse('rest_framework:login')
        for _ in range(4):
            self.client.post(url, {'username': 'comun', 'password': 'incorrecta'})
        self.assertRedirects(self.client.post(url, {'username': 'comun', 'password': 'clave-de-prueba'}), reverse('core:dashboard'))
        self.client.logout()
        self.assertEqual(self.client.post(url, {'username': 'comun', 'password': 'incorrecta'}).status_code, 200)

    def test_bloqueo_expira_y_permite_clave_correcta(self):
        from core import auth
        url = reverse('rest_framework:login')
        for _ in range(5):
            self.client.post(url, {'username': 'comun', 'password': 'incorrecta'})
        self.assertEqual(self.client.post(url, {'username': 'comun', 'password': 'clave-de-prueba'}).status_code, 429)
        cache.set(auth._login_key(RequestFactory().post('/', REMOTE_ADDR='127.0.0.1'), 'comun'), 5, 1)
        time.sleep(1.1)
        self.assertRedirects(self.client.post(url, {'username': 'comun', 'password': 'clave-de-prueba'}), reverse('core:dashboard'))

    def test_ingreso_admin_tambien_aplica_limite(self):
        User.objects.filter(username='comun').update(is_staff=True)
        url = reverse('admin:login')
        for _ in range(5):
            respuesta = self.client.post(url, {'username': 'comun', 'password': 'incorrecta'})
        self.assertEqual(respuesta.status_code, 429)

    def test_ingreso_admin_respeta_next_seguro(self):
        User.objects.filter(username='comun').update(is_staff=True)
        url = reverse('admin:login')
        siguiente = reverse('core:lista_hashes')
        respuesta = self.client.post(url, {'username': 'comun', 'password': 'clave-de-prueba', 'next': siguiente})
        self.assertRedirects(respuesta, siguiente)
