import discord
from discord.ext import commands, tasks
from discord import app_commands
import datetime
import os
from dotenv import load_dotenv
 
load_dotenv()
TOKEN = os.getenv("DISCORD_TOKEN")
 
if not TOKEN:
    raise ValueError("DISCORD_TOKEN manquant dans le fichier .env")
 
# ─────────────────────────────────────────────
#  COULEUR ROSE SAUMON
# ─────────────────────────────────────────────
COULEUR = 0xFF8DA1  # rose
 
# ─────────────────────────────────────────────
#  STOCKAGE EN MÉMOIRE PAR GUILD
# ─────────────────────────────────────────────
# config[guild_id] = {
#   "channel_id"     : int | None,
#   "role_id"        : int | None,
#   "heure_presence" : "HH:MM" | None,   ← heure d'envoi automatique
#   "heure_affichee" : "HH:MM" | None,   ← heure affichée dans l'embed (ex: "21:00")
#   "titre_presence" : str,
#   "presences"      : { msg_id: data },
# }
# data = {
#   "present"      : [uid, ...],
#   "absent"       : [uid, ...],
#   "retard"       : { uid: "HH:MM" },
#   "titre"        : str,
#   "rappel_fait"  : bool,
# }
 
config: dict = {}
 
def get_cfg(guild_id: int) -> dict:
    if guild_id not in config:
        config[guild_id] = {
            "channel_id":     None,
            "role_id":        None,
            "heure_presence": None,
            "heure_affichee": None,
            "titre_presence": "Présence",
            "presences":      {},
        }
    return config[guild_id]
 
 
# ─────────────────────────────────────────────
#  BUILDER EMBED PRÉSENCE
# ─────────────────────────────────────────────
 
def build_embed(data: dict, titre: str) -> discord.Embed:
    now       = datetime.datetime.now()
    date_str  = now.strftime("%d/%m/%Y")
    heure_aff = data.get("heure_affichee") or now.strftime("%H:%M")
    embed = discord.Embed(
        title=titre,
        description=f"**{date_str} à {heure_aff}**\nClique sur un bouton pour indiquer ton statut.",
        color=COULEUR,
    )
    presents = data.get("present", [])
    absents  = data.get("absent",  [])
    retards  = data.get("retard",  {})
 
    embed.add_field(
        name="Présent ✅",
        value="\n".join(f"{i+1}. <@{u}>" for i, u in enumerate(presents)) or "Aucun",
        inline=False,
    )
    embed.add_field(
        name="Absent ❌",
        value="\n".join(f"{i+1}. <@{u}>" for i, u in enumerate(absents)) or "Aucun",
        inline=False,
    )
    embed.add_field(
        name="Retard ⏳",
        value="\n".join(f"{i+1}. <@{u}> — arrivée {h}" for i, (u, h) in enumerate(retards.items())) or "Aucun",
        inline=False,
    )
    embed.set_footer(text="KZ Présence")
    return embed
 
 
# ─────────────────────────────────────────────
#  MODAL : HEURE D'ARRIVÉE (retard)
# ─────────────────────────────────────────────
 
class RetardModal(discord.ui.Modal, title="Heure d'arrivée"):
    heure = discord.ui.TextInput(
        label="À quelle heure arrives-tu ?",
        placeholder="Ex: 22:00",
        max_length=5,
        required=True,
    )
 
    def __init__(self, message_id: int, guild_id: int):
        super().__init__()
        self.message_id = message_id
        self.guild_id   = guild_id
 
    async def on_submit(self, interaction: discord.Interaction):
        uid  = interaction.user.id
        cfg  = get_cfg(self.guild_id)
        data = cfg["presences"].get(self.message_id)
 
        if not data:
            await interaction.response.send_message("Présence introuvable.", ephemeral=True)
            return
 
        val = self.heure.value.strip()
        if uid in data["present"]: data["present"].remove(uid)
        if uid in data["absent"]:  data["absent"].remove(uid)
        data["retard"][uid] = val
 
        await interaction.message.edit(embed=build_embed(data, data.get("titre", "Présence")))
        await interaction.response.send_message(
            f"Tu es en retard — arrivée prévue à **{val}**.", ephemeral=True
        )
 
 
# ─────────────────────────────────────────────
#  VIEW : BOUTONS PRÉSENCE
# ─────────────────────────────────────────────
 
class PresenceView(discord.ui.View):
    def __init__(self, guild_id: int, message_id: int = None):
        super().__init__(timeout=None)
        self.guild_id   = guild_id
        self.message_id = message_id
 
    def _resolve(self, interaction: discord.Interaction):
        msg_id = interaction.message.id if interaction.message else self.message_id
        data   = get_cfg(interaction.guild_id)["presences"].get(msg_id)
        return msg_id, data
 
    @discord.ui.button(label="Présent", style=discord.ButtonStyle.success, custom_id="kz_present")
    async def btn_present(self, interaction: discord.Interaction, _btn):
        msg_id, data = self._resolve(interaction)
        uid = interaction.user.id
        if not data:
            return await interaction.response.send_message("Présence introuvable.", ephemeral=True)
        if uid in data["present"]:
            return await interaction.response.send_message("Tu es déjà marqué présent.", ephemeral=True)
        if uid in data["absent"]: data["absent"].remove(uid)
        if uid in data["retard"]: del data["retard"][uid]
        data["present"].append(uid)
        await interaction.message.edit(embed=build_embed(data, data.get("titre", "Présence")))
        await interaction.response.send_message("Tu es marqué **présent**.", ephemeral=True)
 
    @discord.ui.button(label="Absent", style=discord.ButtonStyle.danger, custom_id="kz_absent")
    async def btn_absent(self, interaction: discord.Interaction, _btn):
        msg_id, data = self._resolve(interaction)
        uid = interaction.user.id
        if not data:
            return await interaction.response.send_message("Présence introuvable.", ephemeral=True)
        if uid in data["absent"]:
            return await interaction.response.send_message("Tu es déjà marqué absent.", ephemeral=True)
        if uid in data["present"]: data["present"].remove(uid)
        if uid in data["retard"]:  del data["retard"][uid]
        data["absent"].append(uid)
        await interaction.message.edit(embed=build_embed(data, data.get("titre", "Présence")))
        await interaction.response.send_message("Tu es marqué **absent**.", ephemeral=True)
 
    @discord.ui.button(label="Retard", style=discord.ButtonStyle.secondary, custom_id="kz_retard")
    async def btn_retard(self, interaction: discord.Interaction, _btn):
        msg_id, _ = self._resolve(interaction)
        await interaction.response.send_modal(
            RetardModal(message_id=msg_id, guild_id=interaction.guild_id)
        )
 
 
# ─────────────────────────────────────────────
#  SÉLECTEUR DE SALON
# ─────────────────────────────────────────────
 
class SalonSelect(discord.ui.ChannelSelect):
    def __init__(self):
        super().__init__(
            placeholder="Choisis le salon de présence",
            channel_types=[discord.ChannelType.text],
            min_values=1,
            max_values=1,
            custom_id="kz_salon",
            row=0,
        )
 
    async def callback(self, interaction: discord.Interaction):
        get_cfg(interaction.guild_id)["channel_id"] = self.values[0].id
        await interaction.response.send_message(
            f"Salon défini : <#{self.values[0].id}>", ephemeral=True
        )
 
 
# ─────────────────────────────────────────────
#  SÉLECTEUR DE RÔLE
# ─────────────────────────────────────────────
 
class RoleSelect(discord.ui.RoleSelect):
    def __init__(self):
        super().__init__(
            placeholder="Choisis le rôle à mentionner",
            min_values=1,
            max_values=1,
            custom_id="kz_role",
            row=1,
        )
 
    async def callback(self, interaction: discord.Interaction):
        get_cfg(interaction.guild_id)["role_id"] = self.values[0].id
        await interaction.response.send_message(
            f"Rôle défini : <@&{self.values[0].id}>", ephemeral=True
        )
 
 
# ─────────────────────────────────────────────
#  MODAL : CONFIGURER LA PRÉSENCE AUTO
#  (heure d'envoi, heure affichée, titre)
# ─────────────────────────────────────────────
 
class ConfigPresenceModal(discord.ui.Modal, title="Configurer la présence auto"):
    heure_envoi = discord.ui.TextInput(
        label="Heure d'envoi (HH:MM)",
        placeholder="Ex: 20:30 — heure à laquelle le bot envoie le message",
        max_length=5,
        required=True,
    )
    heure_affichee = discord.ui.TextInput(
        label="Heure affichée (Ex: 21:00)",
        placeholder="Heure affichée dans l'embed de présence",
        max_length=5,
        required=True,
    )
    titre = discord.ui.TextInput(
        label="Titre de la présence",
        placeholder="Ex: Présence Entraînement",
        default="Présence",
        required=False,
    )
 
    async def on_submit(self, interaction: discord.Interaction):
        cfg = get_cfg(interaction.guild_id)
 
        # Validation des heures
        for val in [self.heure_envoi.value.strip(), self.heure_affichee.value.strip()]:
            try:
                datetime.datetime.strptime(val, "%H:%M")
            except ValueError:
                return await interaction.response.send_message(
                    f"Format invalide pour `{val}`. Utilise HH:MM (ex: 21:30).", ephemeral=True
                )
 
        cfg["heure_presence"] = self.heure_envoi.value.strip()
        cfg["heure_affichee"] = self.heure_affichee.value.strip()
        cfg["titre_presence"] = self.titre.value.strip() or "Présence"
 
        await interaction.response.send_message(
            f"Configuration sauvegardée.\n"
            f"• Heure d'envoi : **{cfg['heure_presence']}**\n"
            f"• Heure affichée : **{cfg['heure_affichee']}**\n"
            f"• Titre : **{cfg['titre_presence']}**",
            ephemeral=True,
        )
 
 
# ─────────────────────────────────────────────
#  MODAL : CONFIGURER LES PINGS
# ─────────────────────────────────────────────
 
class ConfigPingModal(discord.ui.Modal, title="Configurer les pings"):
    debut = discord.ui.TextInput(
        label="Premier ping (HH:MM)",
        placeholder="Ex: 19:00 — heure du premier rappel avant la présence",
        max_length=5,
        required=True,
    )
    fin = discord.ui.TextInput(
        label="Fin des pings (HH:MM)",
        placeholder="Ex: 21:00",
        max_length=5,
        required=True,
    )
    intervalle = discord.ui.TextInput(
        label="Intervalle entre les pings (minutes)",
        placeholder="Ex: 30",
        default="30",
        max_length=4,
        required=True,
    )
 
    async def on_submit(self, interaction: discord.Interaction):
        cfg = get_cfg(interaction.guild_id)
 
        for val in [self.debut.value.strip(), self.fin.value.strip()]:
            try:
                datetime.datetime.strptime(val, "%H:%M")
            except ValueError:
                return await interaction.response.send_message(
                    f"Format invalide pour `{val}`. Utilise HH:MM.", ephemeral=True
                )
        try:
            intervalle = int(self.intervalle.value.strip())
        except ValueError:
            return await interaction.response.send_message(
                "L'intervalle doit être un nombre entier.", ephemeral=True
            )
 
        cfg["ping_debut"]     = self.debut.value.strip()
        cfg["ping_fin"]       = self.fin.value.strip()
        cfg["ping_intervalle"]= intervalle
 
        await interaction.response.send_message(
            f"Pings configurés.\n"
            f"• Premier ping : **{cfg['ping_debut']}**\n"
            f"• Fin des pings : **{cfg['ping_fin']}**\n"
            f"• Intervalle : **{intervalle} min**",
            ephemeral=True,
        )
 
 
# ─────────────────────────────────────────────
#  VIEW : SETUP — onglet "Configurer la présence"
# ─────────────────────────────────────────────
 
class SetupPresenceView(discord.ui.View):
    """Vue affichée quand on clique 'Configurer la présence'."""
 
    def __init__(self):
        super().__init__(timeout=300)
        self.add_item(RoleSelect())    # row=1
        self.add_item(SalonSelect())   # row=0
 
    @discord.ui.button(label="Valider la configuration", style=discord.ButtonStyle.success, row=2)
    async def valider(self, interaction: discord.Interaction, _btn):
        cfg = get_cfg(interaction.guild_id)
        await interaction.response.send_modal(ConfigPresenceModal())
 
 
# ─────────────────────────────────────────────
#  VIEW : SETUP — onglet "Configurer les pings"
# ─────────────────────────────────────────────
 
class SetupPingView(discord.ui.View):
    """Vue affichée quand on clique 'Configurer les pings'."""
 
    def __init__(self, cfg: dict):
        super().__init__(timeout=300)
        self._cfg = cfg
 
    @discord.ui.button(label="Modifier les pings", style=discord.ButtonStyle.primary, row=0)
    async def modifier(self, interaction: discord.Interaction, _btn):
        await interaction.response.send_modal(ConfigPingModal())
 
    @discord.ui.button(label="Réinitialiser les pings", style=discord.ButtonStyle.danger, row=0)
    async def reinit(self, interaction: discord.Interaction, _btn):
        cfg = get_cfg(interaction.guild_id)
        cfg.pop("ping_debut",      None)
        cfg.pop("ping_fin",        None)
        cfg.pop("ping_intervalle", None)
        await interaction.response.send_message(
            "Pings réinitialisés. Le mode par défaut est actif.", ephemeral=True
        )
 
 
# ─────────────────────────────────────────────
#  VIEW : SETUP PRINCIPAL
# ─────────────────────────────────────────────
 
class SetupView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=300)
 
    # ── Ligne 0 ──────────────────────────────
    @discord.ui.button(label="Configurer la présence", style=discord.ButtonStyle.primary, row=0)
    async def btn_config_presence(self, interaction: discord.Interaction, _btn):
        embed = discord.Embed(
            title="Configurer la présence",
            description="Choisis le rôle et le salon de présence.",
            color=COULEUR,
        )
        await interaction.response.send_message(embed=embed, view=SetupPresenceView(), ephemeral=True)
 
    @discord.ui.button(label="Configurer les pings", style=discord.ButtonStyle.primary, row=0)
    async def btn_config_pings(self, interaction: discord.Interaction, _btn):
        cfg = get_cfg(interaction.guild_id)
        debut     = cfg.get("ping_debut",      None)
        fin       = cfg.get("ping_fin",        None)
        intervalle= cfg.get("ping_intervalle", 120)
        heure_p   = cfg.get("heure_presence",  None)
 
        if debut and fin:
            desc = (
                f"• Premier ping = **{debut}**\n"
                f"• Fin des pings = **{fin}**\n"
                f"• Intervalle = **{intervalle} min**"
            )
        else:
            debut_defaut = "présence +2h" if not heure_p else f"{heure_p} (heure envoi)"
            desc = (
                "Aucune configuration personnalisée.\n"
                "Mode par défaut actif :\n"
                f"• Premier ping = **présence +2h**\n"
                f"• Fin des pings = **21:00**\n"
                "• Intervalle = **120 min**"
            )
 
        embed = discord.Embed(
            title="Configuration des pings",
            description=desc,
            color=COULEUR,
        )
        await interaction.response.send_message(embed=embed, view=SetupPingView(cfg), ephemeral=True)
 
    # ── Ligne 1 ──────────────────────────────
    @discord.ui.button(label="Envoyer une présence manuellement", style=discord.ButtonStyle.secondary, row=1)
    async def btn_send_manual(self, interaction: discord.Interaction, _btn):
        cfg = get_cfg(interaction.guild_id)
        if not cfg["channel_id"]:
            return await interaction.response.send_message(
                "Configure d'abord un salon via **Configurer la présence**.", ephemeral=True
            )
        channel = interaction.guild.get_channel(cfg["channel_id"])
        if not channel:
            return await interaction.response.send_message("Salon introuvable.", ephemeral=True)
 
        role  = interaction.guild.get_role(cfg["role_id"]) if cfg["role_id"] else None
        titre = cfg.get("titre_presence", "Présence")
        data  = {"present": [], "absent": [], "retard": {}, "titre": titre, "rappel_fait": False, "heure_affichee": cfg.get("heure_affichee")}
        embed = build_embed(data, titre)
        msg   = await channel.send(content=role.mention if role else None, embed=embed)
        cfg["presences"][msg.id] = data
        await msg.edit(view=PresenceView(guild_id=interaction.guild_id, message_id=msg.id))
        await interaction.response.send_message(f"Présence envoyée dans <#{channel.id}>.", ephemeral=True)
 
    @discord.ui.button(label="Envoyer un ping immédiat", style=discord.ButtonStyle.secondary, row=1)
    async def btn_ping_immed(self, interaction: discord.Interaction, _btn):
        cfg = get_cfg(interaction.guild_id)
        if not cfg["channel_id"] or not cfg["role_id"]:
            return await interaction.response.send_message(
                "Configure d'abord un salon et un rôle.", ephemeral=True
            )
        channel = interaction.guild.get_channel(cfg["channel_id"])
        role    = interaction.guild.get_role(cfg["role_id"])
        if not channel or not role:
            return await interaction.response.send_message("Salon ou rôle introuvable.", ephemeral=True)
        await channel.send(f"{role.mention} Pensez à faire votre présence !")
        await interaction.response.send_message("Ping envoyé.", ephemeral=True)
 
    # ── Ligne 2 ──────────────────────────────
    @discord.ui.button(label="Voir la config actuelle", style=discord.ButtonStyle.success, row=2)
    async def btn_voir_config(self, interaction: discord.Interaction, _btn):
        cfg     = get_cfg(interaction.guild_id)
        channel = f"<#{cfg['channel_id']}>" if cfg["channel_id"] else "Non défini"
        role    = f"<@&{cfg['role_id']}>"   if cfg["role_id"]    else "Non défini"
        heure_e = cfg.get("heure_presence") or "Non défini"
        heure_a = cfg.get("heure_affichee") or "Non défini"
        titre   = cfg.get("titre_presence") or "Présence"
 
        embed = discord.Embed(title="Configuration actuelle", color=COULEUR)
        embed.add_field(name="Salon",          value=channel, inline=True)
        embed.add_field(name="Rôle",           value=role,    inline=True)
        embed.add_field(name="Heure d'envoi",  value=heure_e, inline=True)
        embed.add_field(name="Heure affichée", value=heure_a, inline=True)
        embed.add_field(name="Titre",          value=titre,   inline=True)
        embed.set_footer(text="KZ Présence")
        await interaction.response.send_message(embed=embed, ephemeral=True)
 
 
# ─────────────────────────────────────────────
#  BOT
# ─────────────────────────────────────────────
 
class KZBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.message_content = True
        intents.members = True
        super().__init__(command_prefix="!", intents=intents)
 
    async def setup_hook(self):
        tache_presence.start()
        tache_rappel.start()
        tache_pings.start()
        await self.tree.sync()
        print("Commandes slash synchronisées.")
 
bot = KZBot()
 
@bot.event
async def on_ready():
    print(f"Connecté : {bot.user}")
    await bot.change_presence(activity=discord.Activity(
        type=discord.ActivityType.watching, name="les présences"
    ))
 
 
# ─────────────────────────────────────────────
#  COMMANDE /setup
# ─────────────────────────────────────────────
 
@bot.tree.command(name="setup", description="Ouvrir le panneau de configuration KZ Présence")
@app_commands.checks.has_permissions(administrator=True)
async def cmd_setup(interaction: discord.Interaction):
    cfg   = get_cfg(interaction.guild_id)
    heure = cfg.get("heure_presence") or "Non défini"
    titre = cfg.get("titre_presence") or "Présence"
 
    embed = discord.Embed(
        title="KZ Présence — Panel de configuration",
        description=(
            "Bienvenue dans la configuration de la présence.\n\n"
            "**Configurer la présence** — rôle, salon, titre, heure\n"
            "**Configurer les pings** — début, fin, intervalle\n"
            "**Envoyer une présence** manuellement\n"
            "**Envoyer un ping** immédiat\n\n"
            f"Config actuelle — Heure envoi : **{heure}** | Titre : **{titre}**"
        ),
        color=COULEUR,
    )
    embed.set_footer(text="KZ Présence • Panel Admin")
    await interaction.response.send_message(embed=embed, view=SetupView(), ephemeral=True)
 
@cmd_setup.error
async def setup_error(interaction: discord.Interaction, error):
    if isinstance(error, app_commands.MissingPermissions):
        await interaction.response.send_message("Permission refusée.", ephemeral=True)
 
 
# ─────────────────────────────────────────────
#  COMMANDE /presence  (manuelle avec titre optionnel)
# ─────────────────────────────────────────────
 
@bot.tree.command(name="presence", description="Envoyer une présence manuellement")
@app_commands.describe(titre="Titre affiché sur l'embed (optionnel)")
@app_commands.checks.has_permissions(manage_messages=True)
async def cmd_presence(interaction: discord.Interaction, titre: str = None):
    cfg        = get_cfg(interaction.guild_id)
    titre      = titre or cfg.get("titre_presence") or "Présence"
    channel_id = cfg.get("channel_id") or interaction.channel_id
    channel    = interaction.guild.get_channel(channel_id)
 
    if not channel:
        return await interaction.response.send_message("Salon introuvable.", ephemeral=True)
 
    role  = interaction.guild.get_role(cfg["role_id"]) if cfg.get("role_id") else None
    data  = {"present": [], "absent": [], "retard": {}, "titre": titre, "rappel_fait": False, "heure_affichee": cfg.get("heure_affichee")}
    embed = build_embed(data, titre)
    msg   = await channel.send(content=role.mention if role else None, embed=embed)
    cfg["presences"][msg.id] = data
    await msg.edit(view=PresenceView(guild_id=interaction.guild_id, message_id=msg.id))
    await interaction.response.send_message(
        f"Présence **{titre}** envoyée dans <#{channel.id}>.", ephemeral=True
    )
 
 
# ─────────────────────────────────────────────
#  TÂCHE : ENVOI AUTO DE LA PRÉSENCE (chaque minute)
# ─────────────────────────────────────────────
 
sent_today: set = set()
 
@tasks.loop(minutes=1)
async def tache_presence():
    now_str = datetime.datetime.now().strftime("%H:%M")
    if now_str == "00:00":
        sent_today.clear()
 
    for guild in bot.guilds:
        cfg   = get_cfg(guild.id)
        heure = cfg.get("heure_presence")
        if not heure or now_str != heure or guild.id in sent_today:
            continue
 
        channel = guild.get_channel(cfg["channel_id"]) if cfg["channel_id"] else None
        if not channel:
            continue
 
        sent_today.add(guild.id)
        role  = guild.get_role(cfg["role_id"]) if cfg["role_id"] else None
        titre = cfg.get("titre_presence", "Présence")
        data  = {"present": [], "absent": [], "retard": {}, "titre": titre, "rappel_fait": False, "heure_affichee": cfg.get("heure_affichee")}
        embed = build_embed(data, titre)
        msg   = await channel.send(content=role.mention if role else None, embed=embed)
        cfg["presences"][msg.id] = data
        await msg.edit(view=PresenceView(guild_id=guild.id, message_id=msg.id))
 
@tache_presence.before_loop
async def before_presence():
    await bot.wait_until_ready()
 
 
# ─────────────────────────────────────────────
#  TÂCHE : RAPPEL 1H30 AVANT (ceux qui n'ont pas répondu)
# ─────────────────────────────────────────────
 
@tasks.loop(minutes=1)
async def tache_rappel():
    now = datetime.datetime.now()
    now_str = now.strftime("%H:%M")
 
    for guild in bot.guilds:
        cfg   = get_cfg(guild.id)
        heure = cfg.get("heure_presence")
        if not heure:
            continue
 
        try:
            h_pres = datetime.datetime.strptime(heure, "%H:%M").replace(
                year=now.year, month=now.month, day=now.day
            )
        except ValueError:
            continue
 
        h_rappel = (h_pres - datetime.timedelta(minutes=90)).strftime("%H:%M")
        if now_str != h_rappel:
            continue
 
        role_id    = cfg.get("role_id")
        channel_id = cfg.get("channel_id")
        if not role_id or not channel_id:
            continue
 
        channel = guild.get_channel(channel_id)
        role    = guild.get_role(role_id)
        if not channel or not role:
            continue
 
        presences = list(cfg["presences"].values())
        if not presences:
            await channel.send(
                f"{role.mention} La présence commence dans **1h30**, pensez à vous préparer !"
            )
            continue
 
        derniere = presences[-1]
        if derniere.get("rappel_fait"):
            continue
        derniere["rappel_fait"] = True
 
        ont_repondu = (
            set(derniere["present"])
            | set(derniere["absent"])
            | set(derniere["retard"].keys())
        )
        pas_repondu = [
            m for m in guild.members
            if role in m.roles and m.id not in ont_repondu and not m.bot
        ]
        if pas_repondu:
            mentions = " ".join(m.mention for m in pas_repondu)
            await channel.send(
                f"{mentions}\nLa présence commence dans **1h30** — tu n'as pas encore indiqué ta disponibilité !"
            )
 
@tache_rappel.before_loop
async def before_rappel():
    await bot.wait_until_ready()
 
 
# ─────────────────────────────────────────────
#  TÂCHE : PINGS CONFIGURABLES (début → fin, toutes les X min)
# ─────────────────────────────────────────────
 
pings_envoyes: dict = {}  # guild_id -> set de "HH:MM" déjà pingués aujourd'hui
 
@tasks.loop(minutes=1)
async def tache_pings():
    now     = datetime.datetime.now()
    now_str = now.strftime("%H:%M")
 
    if now_str == "00:00":
        pings_envoyes.clear()
 
    for guild in bot.guilds:
        cfg        = get_cfg(guild.id)
        debut      = cfg.get("ping_debut")
        fin        = cfg.get("ping_fin")
        intervalle = cfg.get("ping_intervalle", 120)
 
        if not debut or not fin:
            continue
        if now_str < debut or now_str > fin:
            continue
 
        # Calculer si on est sur un créneau de ping
        try:
            h_debut = datetime.datetime.strptime(debut, "%H:%M").replace(
                year=now.year, month=now.month, day=now.day
            )
        except ValueError:
            continue
 
        diff = int((now - h_debut).total_seconds() / 60)
        if diff < 0 or diff % intervalle != 0:
            continue
 
        key = f"{guild.id}_{now_str}"
        if key in pings_envoyes:
            continue
        pings_envoyes[key] = True
 
        channel_id = cfg.get("channel_id")
        role_id    = cfg.get("role_id")
        if not channel_id or not role_id:
            continue
        channel = guild.get_channel(channel_id)
        role    = guild.get_role(role_id)
        if not channel or not role:
            continue
 
        await channel.send(f"{role.mention} Pensez à faire votre présence !")
 
@tache_pings.before_loop
async def before_pings():
    await bot.wait_until_ready()
 
 
# ─────────────────────────────────────────────
#  LANCEMENT
# ─────────────────────────────────────────────
 
bot.run(TOKEN)