# Zelar | Piloto para uma habitação

Abrir monitor.html e escolher **Ver exemplo** para experimentar sem conta. Para leituras privadas abrir apenas o endereço do servidor privado. Nunca introduzir chaves no site público de demonstração.

## Ligação direta recomendada para testes

Em máquina privada com Python 3.11+, executar uma vez `python monitor.py --init`. Introduzir localmente App ID, Key ID e App Key da DEMO APPLICATION europeia. Não colocar estes valores no código. A pasta nova ~/.zelar-fp2 contém config.json e, após arranque, a base SQLite com os tokens em texto simples. Proteger a conta local, disco e backups. Não partilhar a pasta. Se já existe configuração, usar o ficheiro atual com direct igual a true e api configurada. Evitar executar dois servidores com a mesma conta.

Executar `python monitor.py` e abrir http://127.0.0.1:8765/ no mesmo computador. Em **Ligar Aqara Home**, usar a chave installer do config.json, pedir o código, validar em dez minutos, procurar o FP2 e associar à divisão. Usar viewer para consultar o painel. A reautorização exige voltar a selecionar os sensores. Não usar contas de casas diferentes na mesma base de dados. Os dados históricos permanecem na base. Nunca expor o servidor local à Internet.

O serviço tenta renovar o acesso de sete dias nos últimos 15 minutos. Manter o processo em execução. Uma revogação ou expiração pode obrigar a nova autorização. Consulta o último estado a cada minuto e pode perder eventos intermédios. Uma consulta bem-sucedida não comprova comunicação recente com o equipamento. Para eventos assíncronos, configurar em separado o push abaixo. Não usar o piloto para assistência de emergência.

## Alternativa com HTTP Push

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

## Instalação na aplicação

Para ensaios selecionar DEMO APPLICATION e Europe na consola. Usar o accessToken da conta Aqara Home autorizada para esse mesmo projeto. Não misturar credenciais entre projetos. No JSON privado acrescentar no nível principal installer (chave aleatória distinta de pelo menos 32 caracteres) e api (objeto com appid, keyid e appkey do projeto). A chave de API é diferente da configuração de assinatura do push. Manter /api/setup apenas local. Reiniciar e abrir Instalação no painel. Confirmar no Aqara Home o efeito da alteração antes de confiar em qualquer sinal.

Modo 14.49.85 e montagem lateral 14.57.85. O piloto limita quedas ao teto e reserva presença e zonas para montagem lateral. O teto fica apenas no registo local. Uma resposta de sucesso é aceitação do pedido. A confirmação requer novo relatório do sensor. Validar fisicamente, incluindo possível interrupção de alertas ao mudar de modo. Sem credenciais usar Ver exemplo → Instalação.
