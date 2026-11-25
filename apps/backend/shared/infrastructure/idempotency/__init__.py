"""Idempotency-Key para POST públicos.

    class LeadCreateView(APIView):
        @idempotent
        def post(self, request: Request) -> Response: ...

O cliente manda `Idempotency-Key: <uuid>`. A mesma chave com o mesmo corpo
devolve a resposta guardada (por 24 h); com corpo diferente, 422.
"""
