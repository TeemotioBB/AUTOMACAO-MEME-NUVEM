# Meme Piloto 4.1 • Agenda para duas páginas

## Como instalar no Railway

1. Guarde a versão antiga e preserve o volume montado em /data. Pause a versão anterior com MODO=pausa. Use o mesmo serviço e o mesmo volume para manter o histórico da primeira página. Nunca rode as duas versões em paralelo.
2. No Drive, crie Pendentes e A conferir para cada página. Use quatro pastas distintas, com permissão de mover os MP4. Copie o trecho depois de /folders/ até antes de qualquer ? da URL. Coloque os vídeos diretamente em Pendentes. Limite por vídeo de 100 MiB.
3. Mantenha GOOGLE_ID, GOOGLE_SECRET, GOOGLE_REFRESH, PG_ID e PG_KEY do serviço. As duas páginas usam as mesmas credenciais do Drive e do PhoneGrid. Mantenha IA_VISAO e OPENAI_API_KEY se já usa visão. Não envie chaves ao GitHub.
4. No GitHub, coloque o conteúdo do ZIP na raiz do repositório, com Dockerfile e railway.toml na raiz. No Railway retire qualquer Start Command antigo ou defina python agenda.py. Confira o volume /data, uma réplica, reinício Never e cron */5 * * * *. Não precisa de domínio público.
5. Em Variables, use os nomes abaixo, trocando os exemplos. Se só usa uma página, mantenha AGENDA_2=PAUSA e omita os outros campos com sufixo _2. Comece com SIMULAR. A ausência de AGENDA deixa a respectiva página pausada.

~~~dotenv
AGENDA=SIMULAR
PERFIL=pagina_um
PHONE_ID=12345
PASTA_ID=id_pendentes_um
CONFERIR_ID=id_conferir_um
LEGENDA_REEL=@legenda-reel.txt
HORARIOS=12:00,18:00,21:00
AUTORIZAR=NAO

AGENDA_2=SIMULAR
PERFIL_2=pagina_dois
PHONE_ID_2=67890
PASTA_ID_2=id_pendentes_dois
CONFERIR_ID_2=id_conferir_dois
LEGENDA_REEL_2=Sua legenda da segunda página 😄
HORARIOS_2=12:15,18:15,21:15
AUTORIZAR_2=NAO
~~~

## Como ativar

- SIMULAR mostra horários e janela atual nos logs, sem acessar Drive ou celular. Não testa credenciais.
- PREVIA prepara o Reel no horário com o celular ligado, sem compartilhar nem mover. Consome minutos. Confira a conta conectada, o idioma, a primeira foto de Recentes usada como capa e a legenda de cada aparelho. Use um horário próximo para testar. A prévia ocupa aquele horário do dia.
- ATIVA exige AUTORIZAR=PUBLICAR @pagina_um e, na segunda, AUTORIZAR_2=PUBLICAR @pagina_dois. Substitua os exemplos pelos usuários reais, em minúsculas. Ative uma de cada vez. Aplicar mudanças dentro de uma janela ainda livre pode iniciar o envio de imediato.
- PAUSA desliga a agenda daquela página. MODO e TESTE_ID antigos não controlam agenda.py. Os arquivos em historico explicam apenas o piloto antigo.

Horário de Brasília, diariamente, formato HH:MM. Use intervalos de pelo menos 15 minutos na mesma página. O cron verifica a cada cinco minutos e termina. O horário inicia o preparo e pode atrasar. A janela dura 15 minutos. Cada horário permite uma tentativa, inclusive se faltar vídeo ou ocorrer uma falha. Uma janela perdida não acumula. As páginas rodam em sequência, por isso prefira horários alternados. Fora das janelas só há acesso externo se faltar mover algum vídeo. A execução do Railway pode gerar custos.

## O que acontece com os vídeos

Cada página tem um celular e uma fila próprios. O sorteio considera os MP4 elegíveis. O sistema evita repetir o mesmo ID ou conteúdo idêntico na mesma página, mesmo se mudar o nome. A mesma mídia em páginas diferentes é permitida. Preserve /data/fila.db e /data/fila_2.db. Não troque os números das páginas depois de ativar.

A legenda é exata, sem código público. Use texto completo, incluindo hashtags, ou @legenda-reel.txt para ler o arquivo incluído. A agenda usa a primeira foto de Recentes, o app Arquivos e a colagem no campo. Não apaga cópias do Android. Acompanhe o espaço no celular.

- Falha antes da tentativa final deixa o vídeo em Pendentes.
- Imediatamente antes do toque final, a fila registra a tentativa. O sistema aguarda 30 segundos após o comando bem-sucedido antes de encerrar a sessão. O vídeo vai para A conferir mesmo quando a resposta do toque se perde. Isso não comprova publicação. Se o movimento falhar, a fila bloqueia o vídeo e o próximo ciclo tenta mover novamente. Se o arquivo mudou, confira manualmente.
- Confira no Instagram antes de apagar qualquer arquivo. Se o vídeo foi publicado, pode removê-lo de A conferir quando quiser. Se não foi publicado, devolva o mesmo arquivo para Pendentes e informe em LIBERAR_REF (ou LIBERAR_REF_2) o código M seguido de dez caracteres que aparece nos logs ao mover o vídeo. No próximo ciclo ATIVA ele será liberado para sorteio. Remova a variável depois. Um vídeo com envio ainda em andamento pode duplicar se você o liberar.
- Pendências antigas em estado incerto ou preparando do piloto devem ser revisadas antes de ativar a primeira página. A agenda não as libera automaticamente.

Testes locais com Python 3.12 e Pillow usando python -m unittest discover. As integrações externas são simuladas.

## Velocidade na versão 4.1

A agenda usa OTIMIZAR=SIM por padrão. Use OTIMIZAR=NAO para restaurar a sequência da 4.0. OTIMIZAR_2 permite escolher separadamente para a segunda página. Na ausência dessa variável, a página 2 segue OTIMIZAR.

Quando falta uma cópia local, o download do Drive ocorre durante o preparo da legenda. A transferência ao celular continua condicionada às verificações do arquivo e da legenda. A limpeza da captura temporária usa o último comando da leitura, com limpeza separada se faltar confirmação. A automação mantém os tempos de estabilização das telas e a espera de 30 s após o toque bem-sucedido.

Teste em PREVIA antes de ativar. Compare nos logs o tempo até preparar o Reel com SIM e NAO, usando horários diferentes e vídeos de tamanhos semelhantes, ambos sem cópia no celular. Em ATIVA o log também mede o tempo até Compartilhar. A medição começa imediatamente antes da sessão do PhoneGrid e exclui a espera pelo cron, a consulta inicial ao Drive e o processamento posterior do Instagram.
