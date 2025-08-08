import discord
from discord import app_commands
from discord.ext import commands
import random
from datetime import datetime, timedelta

intents = discord.Intents.default()
intents.message_content = True
intents.members = True

bot = commands.Bot(command_prefix="!", intents=intents)

# --- Konfiguracja ---
config = {
    "ticket_channel_id": None,
    "ticket_log_channel_id": None,
    "opinion_channel_id": None,
    "portfolio_channel_id": None,
}

cooldowns = {}

# --- Pomocnicze embedy i teksty ---
def create_ticket_embed():
    embed = discord.Embed(title="ARTNIT - Studio graficzne", description="Wybierz typ ticketa, który chcesz otworzyć:", color=0x00aaff)
    embed.add_field(name="Kupno grafik", value="Otwórz ticket w celu zamówienia grafiki.", inline=False)
    embed.add_field(name="Pomoc", value="Otwórz ticket jeśli potrzebujesz pomocy.", inline=False)
    embed.add_field(name="Nawiązanie partnerstwa", value="Otwórz ticket w celu omówienia współpracy.", inline=False)
    return embed

def create_opinion_embed(user: discord.User, text: str, stars: int):
    embed = discord.Embed(title="ARTNIT - Studio graficzne", color=0x00aaff)
    embed.add_field(name="Twórca opinii", value=user.mention, inline=False)
    embed.add_field(name="Treść opinii", value=text, inline=False)
    embed.add_field(name="Realizacja zamówienia", value="⭐" * stars + f" ({stars}/5)", inline=False)
    embed.timestamp = datetime.utcnow()
    return embed

def create_portfolio_embed(type_: str, client: str, image_url: str):
    embed = discord.Embed(title="ARTNIT - Studio graficzne", color=0x00aaff)
    embed.add_field(name="Typ grafiki", value=type_, inline=False)
    embed.add_field(name="Dla", value=client, inline=False)
    embed.set_image(url=image_url)
    embed.timestamp = datetime.utcnow()
    return embed

# --- Komendy konfiguracyjne (tylko admin) ---
@bot.tree.command(name="ustawkanaly", description="Ustaw kanały dla ticketów, opinii i portfolio")
@app_commands.describe(
    ticket="Kanał, gdzie będzie panel ticketów",
    ticketlog="Kanał gdzie będą logi z ticketów",
    opinion="Kanał na opinie",
    portfolio="Kanał na portfolio"
)
@commands.has_permissions(administrator=True)
async def ustawkanaly(interaction: discord.Interaction, ticket: discord.TextChannel, ticketlog: discord.TextChannel, opinion: discord.TextChannel, portfolio: discord.TextChannel):
    config["ticket_channel_id"] = ticket.id
    config["ticket_log_channel_id"] = ticketlog.id
    config["opinion_channel_id"] = opinion.id
    config["portfolio_channel_id"] = portfolio.id
    await interaction.response.send_message("Kanały zostały ustawione.", ephemeral=True)

    # Wyślij panel ticketowy do kanału ticketowego
    embed = create_ticket_embed()
    view = TicketView()
    await ticket.purge(limit=100)  # Opcjonalne czyszczenie
    await ticket.send(embed=embed, view=view)

# --- Ticket system ---
class TicketView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(TicketButton(label="Kupno grafik", style=discord.ButtonStyle.primary, custom_id="ticket_kupno"))
        self.add_item(TicketButton(label="Pomoc", style=discord.ButtonStyle.success, custom_id="ticket_pomoc"))
        self.add_item(TicketButton(label="Nawiązanie partnerstwa", style=discord.ButtonStyle.secondary, custom_id="ticket_partner"))

class TicketButton(discord.ui.Button):
    def __init__(self, label, style, custom_id):
        super().__init__(label=label, style=style, custom_id=custom_id)

    async def callback(self, interaction: discord.Interaction):
        user = interaction.user
        guild = interaction.guild
        category = discord.utils.get(guild.categories, name="Tickety")
        if not category:
            category = await guild.create_category("Tickety")

        # Sprawdź czy użytkownik ma już ticket
        existing = discord.utils.get(guild.channels, topic=f"Ticket użytkownika {user.id}")
        if existing:
            await interaction.response.send_message(f"Masz już otwarty ticket: {existing.mention}", ephemeral=True)
            return

        overwrites = {
            guild.default_role: discord.PermissionOverwrite(read_messages=False),
            user: discord.PermissionOverwrite(read_messages=True, send_messages=True),
            guild.me: discord.PermissionOverwrite(read_messages=True, send_messages=True)
        }
        channel_name = f"ticket-{user.name}".lower()
        channel = await guild.create_text_channel(channel_name, category=category, overwrites=overwrites, topic=f"Ticket użytkownika {user.id}")

        # Dodaj przycisk zamknięcia ticketa
        view = CloseTicketView()
        await channel.send("Ticket został otwarty.", view=view)

        # Wiadomość powitalna zależnie od typu ticketa
        if self.custom_id == "ticket_kupno":
            msg = f"Hej {user.mention}, napisz, jaką grafikę chcesz, co ma się na niej znajdować oraz wszelkie szczegóły zamówienia."
        elif self.custom_id == "ticket_pomoc":
            msg = f"Cześć {user.mention}, w czym możemy Ci pomóc? Napisz szczegóły swojego problemu."
        elif self.custom_id == "ticket_partner":
            msg = f"Witaj {user.mention}, napisz proszę tematykę swojego serwera oraz na czym opiera się współpraca."
        else:
            msg = "Dziękujemy za kontakt!"

        await channel.send(msg)

        # Logowanie ticketa
        log_channel = guild.get_channel(config["ticket_log_channel_id"])
        if log_channel:
            await log_channel.send(f"**{self.label}** - {user} otworzył ticket: {channel.mention}")

        await interaction.response.send_message(f"Ticket został otwarty: {channel.mention}", ephemeral=True)

# View i button do zamykania ticketu
class CloseTicketView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(CloseTicketButton())

class CloseTicketButton(discord.ui.Button):
    def __init__(self):
        super().__init__(label="Zamknij ticket", style=discord.ButtonStyle.danger)

    async def callback(self, interaction: discord.Interaction):
        channel = interaction.channel
        guild = interaction.guild

        # Pobierz wszystkie wiadomości z kanału i stwórz log tekstowy
        messages = []
        async for msg in channel.history(limit=None, oldest_first=True):
            time_str = msg.created_at.strftime("%Y-%m-%d %H:%M")
            author = msg.author.display_name
            content = msg.content
            messages.append(f"[{time_str}] {author}: {content}")

        log_text = "\n".join(messages)
        file = discord.File(fp=discord.BytesIO(log_text.encode("utf-8")), filename=f"ticket-{channel.name}.txt")

        # Wyślij log do kanału logów
        log_channel = guild.get_channel(config["ticket_log_channel_id"])
        if log_channel:
            await log_channel.send(f"Ticket {channel.name} został zamknięty przez {interaction.user.mention}. Oto zapis rozmowy:", file=file)

        await interaction.response.send_message("Ticket zostanie zamknięty za 5 sekund.", ephemeral=True)
        await asyncio.sleep(5)
        await channel.delete(reason=f"Ticket zamknięty przez {interaction.user}")

# --- Komenda /opinia ---
class OpinionModal(discord.ui.Modal, title="Dodaj opinię o ARTNIT Studio"):
    opinia = discord.ui.TextInput(label="Treść opinii", style=discord.TextStyle.paragraph, placeholder="Opisz swoje odczucia związane z grafiką...", required=True, max_length=500)
    gwiazdki = discord.ui.TextInput(label="Ocena (1-5)", placeholder="Podaj ocenę w gwiazdkach", required=True, max_length=1)

    async def on_submit(self, interaction: discord.Interaction):
        user = interaction.user
        try:
            stars = int(self.gwiazdki.value)
            if stars < 1 or stars > 5:
                await interaction.response.send_message("Ocena musi być od 1 do 5!", ephemeral=True)
                return
        except ValueError:
            await interaction.response.send_message("Ocena musi być liczbą od 1 do 5!", ephemeral=True)
            return

        channel = interaction.guild.get_channel(config["opinion_channel_id"])
        if not channel:
            await interaction.response.send_message("Kanał na opinie nie jest ustawiony!", ephemeral=True)
            return

        embed = create_opinion_embed(user, self.opinia.value, stars)
        await channel.send(embed=embed)
        await interaction.response.send_message("Dziękujemy za Twoją opinię!", ephemeral=True)

@bot.tree.command(name="opinia", description="Dodaj opinię o ARTNIT Studio")
async def opinia(interaction: discord.Interaction):
    modal = OpinionModal()
    await interaction.response.send_modal(modal)

# --- Komenda /portfolio (tylko dla Ciebie) ---
class PortfolioModal(discord.ui.Modal, title="Dodaj portfolio"):

    typ = discord.ui.TextInput(label="Typ (Miniaturka, Banner, Avatar, Portfolio)", placeholder="Np. Miniaturka", required=True, max_length=50)
    klient = discord.ui.TextInput(label="Dla kogo", placeholder="Dla kogo jest ta grafika?", required=True, max_length=100)
    # Usuwamy link i zastępujemy załącznikiem - discord.py nie wspiera uploadów w modalach więc załatwimy to inaczej

    def __init__(self):
        super().__init__()
        self.image_url = None

    async def on_submit(self, interaction: discord.Interaction):
        # Sprawdź czy to Ty
        if interaction.user.id != YOUR_USER_ID:
            await interaction.response.send_message("Nie masz dostępu do tej komendy.", ephemeral=True)
            return

        # Pobierz załączniki z interakcji (uwaga: modal nie pozwala na upload, więc załącznik trzeba wysłać razem z komendą, co wymaga zmiany sposobu wywołania)
        # Zrobimy prostą alternatywę: po wysłaniu komendy bot odpowiada prośbą o wysłanie zdjęcia w ciągu 60s

        await interaction.response.send_message("Wyślij teraz obrazek (plik) w ciągu 60 sekund.", ephemeral=True)

        def check(m):
            return m.author == interaction.user and m.channel == interaction.channel and len(m.attachments) > 0

        try:
            msg = await bot.wait_for('message', check=check, timeout=60)
            attachment = msg.attachments[0]
            self.image_url = attachment.url
        except asyncio.TimeoutError:
            await interaction.followup.send("Nie wysłałeś obrazka na czas.", ephemeral=True)
            return

        channel = interaction.guild.get