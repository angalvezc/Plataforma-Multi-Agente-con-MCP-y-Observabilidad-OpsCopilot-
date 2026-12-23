# Guía: renovación de certificados TLS

## Comprobar la caducidad
```bash
openssl s_client -connect auth.example.com:443 </dev/null | openssl x509 -noout -enddate
```

## Renovación automática
cert-manager renueva los certificados 30 días antes de que caduquen mediante un desafío DNS. Necesita un token válido de la API de DNS, guardado en el secreto `dns-api-token`. El token caduca cada 90 días.

## Renovación manual
1. Genera un token nuevo en el panel del proveedor de DNS y actualiza el secreto `dns-api-token`.
2. Fuerza la renovación: `cmctl renew auth-service-tls`.
3. Verifica la nueva fecha de caducidad.

Los navegadores muestran `ERR_CERT_DATE_INVALID` cuando el certificado ha caducado.
