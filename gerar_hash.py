
import bcrypt
import getpass

while True:
    senha1 = getpass.getpass("Digite a senha: ")
    if len(senha1) < 6:
        print("A senha precisa ter pelo menos 6 caracteres...")
        continue

    senha2 = getpass.getpass("Confirme a senha: ")
    if senha1 != senha2:
        print("As senhas não conferem...")
        continue

    break

hash_bytes = bcrypt.hashpw(senha1.encode("utf-8"), bcrypt.gensalt(rounds=12))
hash_str = hash_bytes.decode("utf-8")
