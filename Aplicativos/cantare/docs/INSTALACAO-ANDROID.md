# Instalação do Cantare no Android

Este guia explica como instalar e testar o aplicativo Cantare no seu dispositivo Android.

## Requisitos do Dispositivo

- Android 7.0 (API 24) ou superior
- Permissão de microfone
- ~50 MB de espaço livre
- Conexão com internet (apenas para download inicial)

## Instalação via GitHub Releases (Recomendado)

### 1. Baixar o APK

1. Acesse: https://github.com/extremejr8-alt/Projetos/releases
2. Encontre a release mais recente (ex: `v0.1.0-alpha`)
3. Baixe o arquivo `app-release-unsigned.apk`

### 2. Permitir Instalação de Fontes Desconhecidas

**Android 8.0+ (Oreo+):**
1. Abra **Configurações** > **Apps** > **Acesso especial** > **Instalar apps desconhecidos**
2. Selecione seu navegador ou gerenciador de arquivos
3. Ative **Permitir desta fonte**

**Android 7.x (Nougat):**
1. Configurações > Segurança
2. Ative **Fontes desconhecidas**

### 3. Instalar o APK

1. Abra o gerenciador de arquivos
2. Navegue até a pasta **Download**
3. Toque em `app-release-unsigned.apk`
2. Toque em **Instalar**
3. Aguarde a conclusão
4. Toque em **Abrir**

## Instalação via ADB (Desenvolvedores)

```bash
# Conectar dispositivo via USB com depuração USB ativada
adb install -r app-release-unsigned.apk

# Ou instalar versão debug
adb install -r app-debug.apk
```

## Primeiro Uso

### 1. Permissão de Microfone

Na primeira abertura, o app solicitará permissão de microfone:
- Toque em **Permitir**
- Se negar, o acompanhamento vocal não funcionará

### 2. Tela Inicial

- Lista de músicas cadastradas
- Botão **+** para adicionar nova música
- Toque em uma música para abrir

### 3. Cadastrar Primeira Música

1. Toque no botão **+** (canto inferior direito)
2. Preencha:
   - **Título**: Nome da música
   - **Artista**: (opcional)
   - **Letra**: Cole ou digite a letra
3. Use marcadores de seção:
   - `[verse]` - Verso
   - `[chorus]` - Refrão
   - `[bridge]` - Ponte
4. Toque em **Salvar**

### 4. Modo Apresentação

1. Selecione uma música na lista
2. Tela de apresentação abre com a letra
3. Botões disponíveis:
   - **▶/⏸** - Iniciar/Pausar acompanhamento
   - **↑/↓** - Navegar manualmente entre linhas
   - **Reiniciar** - Voltar ao início

## Estados do Reconhecimento Vocal

| Estado | Ícone | Significado |
|--------|-------|-------------|
| ⏳ Aguardando | ⏳ | Aguardando áudio do microfone |
| 🎤 Solicitando | 🎤 | Solicitando permissão de microfone |
| 🔴 Capturando | 🔴 | Gravando áudio do microfone |
| ⚙️ Processando | ⚙️ | Processando áudio capturado |
| 🔍 Reconhecendo | 🔍 | Identificando posição na letra |
| ✅ Ativo | ✅ | Acompanhamento funcionando |
| ⚠️ Modelo indisponível | ⚠️ | Modelo de reconhecimento não carregado |
| ❌ Erro | ❌ | Erro no processamento |

> **Nota**: Na versão atual, o reconhecimento vocal real **não está implementado**. Os estados são apenas visuais. O acompanhamento automático não funciona sem o modelo ONNX.

## Navegação Manual

Enquanto o reconhecimento automático não está disponível:
- Use setas **↑/↓** para navegar entre linhas
- Toque em uma linha para saltar diretamente
- Botão **Reiniciar** volta ao início da música

## Estrutura da Letra

Use marcadores para organizar a música:

```
[verse]
Primeiro verso da música
Segunda linha do verso

[chorus]
Refrão principal
Que se repete várias vezes

[verse]
Segundo verso
Continuação da história

[chorus]
Refrão principal
Que se repete várias vezes

[bridge]
Ponte da música
Parte diferente

[chorus]
Refrão final
```

## Backup e Restauração

### Exportar Biblioteca
1. Configurações (⚙) > **Exportar biblioteca**
2. Arquivo JSON salvo em `Download/Cantare/backup_YYYYMMDD.json`

### Importar Biblioteca
1. Configurações > **Importar biblioteca**
2. Selecione arquivo JSON de backup anterior

## Solução de Problemas

| Problema | Solução |
|----------|---------|
| App não instala | Verifique "Fontes desconhecidas" e versão Android ≥ 7.0 |
| App fecha ao abrir | Verifique Android 7.0+, limpe dados do app |
| Microfone não funciona | Configurações > Apps > Cantare > Permissões > Microfone > Permitir |
| App fecha ao solicitar microfone | Reinstale o app e conceda permissão na primeira vez |
| Letra não carrega | Verifique se a música foi salva corretamente |

## Logs e Debug

```bash
# Ver logs do app
adb logcat -s Cantare

# Ver todos os logs
adb logcat -s Cantare:V *:S
```

## Desinstalação

```bash
adb uninstall com.cantare
```

Ou: Configurações > Apps > Cantare > Desinstalar

## Suporte

- **Issues**: https://github.com/extremejr8-alt/Projetos/issues
- **Documentação**: https://github.com/extremejr8-alt/Projetos/tree/main/Aplicativos/cantare/docs
- **Repositório**: https://github.com/extremejr8-alt/Projetos