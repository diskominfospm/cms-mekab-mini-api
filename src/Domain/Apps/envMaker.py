import os
import textwrap

def makeEnv(village_id, template, domain, name, chatbot_id):
    output_dir = "./deployments/" + name
    filename = ".env"
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)

    # Bersihkan domain agar ALLOWED_HOSTS berupa hostname murni (tanpa https:// atau http:// dan tanpa / di akhir)
    clean_domain = str(domain).replace("https://", "").replace("http://", "").split("/")[0].strip()
    domain_url = f"https://{clean_domain}" if not str(domain).startswith("http") else domain

    env_path = os.path.join(output_dir, filename)
    env = ""

    if template == "react":
        env = textwrap.dedent(f"""\
            VITE_API_URL=https://desa-api.muaraenimkab.go.id
            VITE_DOMAIN_URL={domain_url}
            VITE_VILLAGE_ID={village_id}
            VITE_VILLAGE_NAME={name}
            VITE_CHATBOT_BASE_URL=https://aruna-ai.muaraenimkab.go.id
            VITE_CHATBOT_ID={chatbot_id}
            VITE_GMAPS_API_KEY=AIzaSyCQOfGyVl4ilh_iIacTXYPpQEJT_ZLrBUU
            VITE_GOOGLE_ANALYTICS_ID=G-RL2N190BBK
            ALLOWED_HOSTS={clean_domain}
        """)

    elif template == "next_js":
        env = textwrap.dedent(f"""\
            NEXT_PUBLIC_API_URL=https://desa-api.muaraenimkab.go.id
            NEXT_PUBLIC_DOMAIN_URL={domain_url}
            NEXT_PUBLIC_VILLAGE_ID={village_id}
            NEXT_PUBLIC_VILLAGE_NAME={name}
            NEXT_PUBLIC_CHATBOT_BASE_URL=https://aruna-ai.muaraenimkab.go.id
            NEXT_PUBLIC_CHATBOT_ID={chatbot_id}
            NEXT_PUBLIC_GMAPS_API_KEY=AIzaSyCQOfGyVl4ilh_iIacTXYPpQEJT_ZLrBUU
            NEXT_PUBLIC_GOOGLE_ANALYTICS_ID=G-RL2N190BBK
            ALLOWED_HOSTS={clean_domain}
        """)

    with open(env_path, "w", encoding="utf-8") as f:
        f.write(env.strip() + "\n")

    print(f"Environment file created at {env_path} successfully.")
