# Registro y seguimiento de personas mayores

Aplicación Streamlit para un piloto con datos ficticios, inicio de sesión y acceso a fichas según asignación. Este repositorio contiene el código de la app, no credenciales ni fichas clínicas.

## Publicación en Streamlit Community Cloud

El repositorio contiene solo código público. En Streamlit Community Cloud, configura la aplicación como **privada** y comparte su acceso únicamente con las personas autorizadas. La app además exige inicio de sesión en Supabase y respeta los permisos por asignación.

1. Crea la app desde este repositorio y selecciona `streamlit_app.py`.
2. En los secretos de ejecución de Streamlit (no en GitHub), agrega:

```toml
SUPABASE_URL = "https://TU_PROYECTO.supabase.co"
SUPABASE_KEY = "TU_CLAVE_PUBLICA_ANON_O_PUBLISHABLE"
APP_URL = "https://TU-APP.streamlit.app"
```

3. En Supabase Authentication → URL Configuration, agrega la URL publicada a Redirect URLs y actualiza el Site URL según corresponda.
4. Mantén desactivado el registro público y habilita únicamente las cuentas profesionales invitadas.

## Protección de credenciales

- Este repositorio no debe contener claves de Supabase, archivos de secretos, correos personales ni datos clínicos.
- Usa solo la clave pública `anon`/`publishable` con políticas RLS activas. Nunca uses `service_role`.
- Los secretos se guardan en la configuración de Streamlit Community Cloud.

## Uso del piloto

Usa exclusivamente fichas ficticias hasta que el responsable institucional apruebe privacidad, seguridad y gobernanza de datos de salud. Los indicadores son descriptivos y no reemplazan la evaluación profesional.
