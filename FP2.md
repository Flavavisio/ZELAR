# Zelar | Piloto para uma habitação

Abrir monitor.html e escolher **Ver exemplo** para experimentar sem conta. Para leituras privadas abrir apenas o endereço do servidor privado. Nunca introduzir chaves no site público de demonstração.

## Instalação privada

1. Manter o FP2 no Aqara Home. Criar uma aplicação em https://developer.aqara.com, autorizar a conta na região correta e confirmar que o FP2 aparece na lista de dispositivos autorizados. Obter o subjectId. Confirmar se a aplicação permite HTTP Push de recursos. Se não permitir, interromper a instalação.
2. Criar fora da raiz web e do Git um JSON com permissões 600. Usar o accessToken autorizado, a chave e segredo de assinatura do push e uma chave de leitura independente gerada com python -c "import secrets; print(secrets.token_urlsafe(32))". Renovar manualmente o token quando necessário.

```json
{
 "db":"/var/lib/zelar/fp2.sqlite",
 "viewer":"SUBSTITUIR",
 "token":"SUBSTITUIR",
 "appkey":"SUBSTITUIR",
 "secret":"SUBSTITUIR",
 "devices":{"SUBJECT_ID":{"room":"Sala","model":"lumi.motion.agl001"}}
}
```

3. Criar a pasta privada da base de dados. Executar com Python 3.11 ou superior e relógio sincronizado. Usar ZELAR_CONFIG=/etc/zelar/config.json python monitor.py e abrir http://127.0.0.1:8765/ no servidor ou por túnel privado. Testes com python -m unittest test_monitor.
4. Num proxy HTTPS publicar apenas POST /aqara, limitar pedidos e tempos de ligação, preservar cabeçalhos, desativar registo de segredos. Em Message Push Settings usar HTTP Push, assinatura ativa e All reception mode de recursos numa aplicação dedicada. A verificação do endereço pelo portal ainda carece de ensaio. O recetor exige os cabeçalhos assinados e time em milissegundos. Não desativar a verificação se houver erros.
5. No diagnóstico comparar os recursos com o catálogo do dispositivo e os eventos do Aqara Home. Testar entrada e saída. Validar quedas só com procedimento seguro do fabricante, nunca provocar uma queda. O modelo europeu lumi.motion.agl001 ativa o mapeamento do catálogo Aqara Developer → Device Resource → Europe → FP2. Presença (3.51.85) usa 0 para ausência e 1 para presença. Queda (4.31.85) usa 1 para queda e 2 para suspeita. O valor 0 indica estado normal e pode não ser enviado. Os sinais são históricos. Validar o modo de instalação e cada evento em separado. O catálogo não garante envio simultâneo. Para diagnóstico sem interpretação, omitir model.

O piloto guarda leituras dos dispositivos autorizados, com limpeza de dados anteriores a sete dias na ingestão. Não identifica pessoas, não confirma conectividade contínua, não envia notificações externas nem substitui teleassistência. As plantas e perfis antigos continuam simulados. Usar apenas em bancada.

[Formato](https://opendoc.aqara.com/en/docs/developmanual/messagePush/messagePushFormat.html) · [HTTP Push](https://opendoc.aqara.com/en/docs/developmanual/messagePush/messagePushMode.html)
