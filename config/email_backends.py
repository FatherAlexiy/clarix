"""Консольный e-mail backend для DEBUG, не пишущий MIME в логи.

django.core.mail.backends.console выводит письмо целиком — вместе с адресом
получателя и ссылками с uid/token (сброс пароля, смена email). В docker-логи
так попадают секреты. Здесь вместо письма — одна техническая строка.
"""

from django.core.mail.backends.console import EmailBackend as ConsoleEmailBackend


class SafeConsoleEmailBackend(ConsoleEmailBackend):
    def write_message(self, message):
        self.stream.write('-' * 79 + '\n')
        self.stream.write(f'EMAIL sent: subject={message.subject!r}\n')
        self.stream.write('-' * 79 + '\n')
        self.stream.flush()
