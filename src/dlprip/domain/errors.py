"""Erros estáveis de domínio/aplicação (§17, §19).

A UI exibe apenas `user_message`; `detail` é técnico e já sanitizado, destinado ao log.
"""


class AppError(Exception):
    default_message = "Ocorreu um erro inesperado."

    def __init__(self, user_message: str | None = None, detail: str = ""):
        self.user_message = user_message or self.default_message
        self.detail = detail
        super().__init__(self.user_message)


class InvalidInputError(AppError):
    default_message = "Entrada inválida. Verifique a URL ou os termos digitados."


class MultipleItemsError(InvalidInputError):
    """O link aponta para uma coleção (playlist/álbum), não para um item único."""

    default_message = "Este link contém vários itens (playlist ou coleção)."


class ContentUnavailableError(AppError):
    default_message = "O conteúdo está indisponível (removido, privado ou bloqueado)."


class AuthenticationError(AppError):
    default_message = "O conteúdo exige uma sessão autenticada válida."


class NetworkError(AppError):
    default_message = "Falha de rede ou serviço temporariamente indisponível. Tente novamente."


class DependencyError(AppError):
    default_message = "Uma dependência externa está ausente. Abra o diagnóstico."


class ConversionError(AppError):
    default_message = "Falha na conversão do áudio."


class FileSystemError(AppError):
    default_message = "Não foi possível gravar na pasta escolhida."


class PreviewError(AppError):
    default_message = "Não foi possível reproduzir o preview."


class JobCancelledError(AppError):
    default_message = "Download cancelado."
