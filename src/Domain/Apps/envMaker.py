import os

def makeEnv(village_id,template,domain,name,chatbot_id):
        output_dir = "./deployments/" + name
        filename = ".env"
        if not os.path.exists(output_dir):
            os.makedirs(output_dir)

        env_path = os.path.join(output_dir, filename)
        if(template =="react"):
           env= f"""
                VITE_API_URL=https://desa-api.muaraenimkab.go.id
                VITE_DOMAIN_URL={domain}
                VITE_VILLAGE_ID={village_id}
                VITE_VILLAGE_NAME={name}
                VITE_CHATBOT_BASE_URL=https://aruna-ai.muaraenimkab.go.id
                VITE_CHATBOT_ID={chatbot_id}
                VITE_GMAPS_API_KEY=AIzaSyCQOfGyVl4ilh_iIacTXYPpQEJT_ZLrBUU
                VITE_GOOGLE_ANALYTICS_ID=G-RL2N190BBK
                """
        if(template=='next_js'):
             env= f"""
             NEXT_PUBLIC_API_URL=https://desa-api.muaraenimkab.go.id
             NEXT_PUBLIC_DOMAIN_URL={domain}
             NEXT_PUBLIC_VILLAGE_ID={village_id}
             NEXT_PUBLIC_CHATBOT_BASE_URL=https://aruna-ai.muaraenimkab.go.id
             NEXT_PUBLIC_CHATBOT_ID={chatbot_id}
             NEXT_PUBLIC_GMAPS_API_KEY=AIzaSyCQOfGyVl4ilh_iIacTXYPpQEJT_ZLrBUU
	         NEXT_PUBLIC_GOOGLE_ANALYTICS_ID=G-RL2N190BBK
             """
        with open(env_path, "w") as f:
            f.write(env)
        print(f"Environment file created at {env_path} successfully.")
