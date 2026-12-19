# Modo online experimental

El modo `online` mantiene la conexión del monitor con Golmar mientras la
integración de Home Assistant escucha el timbre. El vídeo local se solicita
cuando se abre la cámara o se pulsa el botón de despertar. La compatibilidad
simultánea con G2Call+ depende del firmware y aún requiere una prueba física.

## Preparación

1. Guarda una copia de seguridad del complemento que funciona y de su
   configuración. Conserva su instalación para poder volver a ella.
2. En la tienda de complementos de Home Assistant añade el repositorio
   `https://github.com/hugorobloximinec/ha-golmar-local#online`. Instala
   Golmar Local Cloud desde ese repositorio. La rama tiene su propia instalación
   y configuración. Los dos complementos usan los mismos puertos, por lo que
   solo uno puede estar iniciado a la vez.
3. En el complemento nuevo selecciona `mode: online` y configura `monitor_ip`
   con la IP reservada del monitor. Copia las opciones del complemento anterior,
   incluidos `device_password` y `video_auth_code` si los utilizabas. Mantén
   `dns_server: false` si utilizas Pi-hole y `video_always_on: false`.
   `auto_offline` no cambia el modo online.
4. Mantén los registros DNS de `golmar.qvcloud.net` y
   `mqttsr1.qvcloud.net` apuntando a la IP de Home Assistant. No redirijas los
   dominios de almacenamiento de la nube. El complemento reenvía las conexiones
   TLS de otros clientes de la LAN al servidor oficial sin descifrarlas. Para
   distinguir el monitor del móvil necesita su IP fija correcta.
5. Detén el complemento anterior, inicia el nuevo y comprueba su registro y
   `/status` en el puerto 8099. El estado esperado es `mode: online` y
   `online_mqtt_connected: true` cuando el monitor se conecte. Si el monitor
   está dormido, puede necesitar una llamada física para reconectarse.

## Prueba

Con G2Call+ abierto, pulsa el timbre y comprueba la notificación de la app y el
evento de Home Assistant. Después abre la cámara en Home Assistant y prueba el
directo desde G2Call+. Las solicitudes de vídeo de la nube tienen prioridad
durante 90 segundos desde la última solicitud observada. El monitor puede
limitar las sesiones de vídeo simultáneas. Si la cámara local se interrumpe,
ciérrala y vuelve a abrirla después de la prueba de la app.

La opción `online_ring_snapshot` permite intentar guardar un fotograma local
al llamar. Está desactivada por defecto porque utiliza la sesión de vídeo del
monitor y puede competir con G2Call+. Requiere credenciales de vídeo válidas.
Home Assistant espera la foto hasta unos 40 segundos. Si la nube solicita
vídeo durante la captura, se abandona la foto local. Las notificaciones y fotos
de la app oficial siguen dependiendo de sus servicios.

Para volver atrás, detén el complemento online y arranca el anterior. Conserva
los registros DNS originales. Si habías cambiado la configuración de la
integración HACS, restaura la versión anterior o recarga la integración según
corresponda. La integración HACS 0.4.27 amplía la espera de las fotos online.

## Seguridad y alcance

El proxy verifica la huella SHA-256 del certificado autofirmado observado en
los servidores de Golmar. Si cambia, la conexión falla hasta revisar la huella
en el código. Los mensajes MQTT de la nube se reenvían sin modificar el
shadow. La apertura local de puerta conserva el mecanismo existente y requiere
las credenciales configuradas. Evita publicar los registros y archivos de
configuración que contengan secretos.
