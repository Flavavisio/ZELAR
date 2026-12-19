# Zelar | Piloto privado para um FP2

Instalar apenas no projeto Zelar confirmado. Aplicar a migração e publicar a função zelar-aqara com os dois ficheiros. A função valida o JWT do Supabase Auth com getUser e exige o UUID do titular autorizado. No servidor definir ZELAR_OWNER_ID, ZELAR_ORIGIN (origem HTTPS da interface), ZELAR_KEY_B64 (32 bytes aleatórios em Base64), AQARA_APP_ID, AQARA_KEY_ID e AQARA_APP_KEY do mesmo projeto europeu. Nunca guardar chaves no Git ou no navegador. Mudar a chave de cifragem exige migrar o estado cifrado.

Enviar POST autenticado para /functions/v1/zelar-aqara com JSON. A sequência é action=send com email, verify com code, find, bind com device e room, read. A nova autorização remove a associação anterior. A renovação ocorre durante uma chamada. Não existe serviço contínuo nesta versão. A leitura é o último valor comunicado, não confirma atividade atual. Sem notificações nem uso em emergência. O painel Python continua separado até ligar o frontend ao Supabase Auth.

Testes com node --test supabase/test-fp2.mjs. Validar também em ambiente Supabase com titular, utilizador distinto e acesso anónimo antes de usar dados reais.
