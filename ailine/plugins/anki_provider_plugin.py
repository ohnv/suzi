from dataclasses import asdict, dataclass
from typing import Any, Protocol, TypedDict, cast, override

import httpx
from pydantic import BaseModel, Field
from textual.widget import Widget

from ailine.core.plugin_interface.base_plugin_interface import (
    PluginInitializationResult,
    PluginState,
    PluginType,
)
from ailine.core.plugin_interface.datasource_provider_plugin import (
    DataSource,
    DataSourceItem,
    DatasourceProviderPlugin,
    FieldValue,
    OrderDirection,
)


class InvokeAnkiConnect(Protocol):
    async def __call__(self, action: str, **params: Any) -> Any:
        ...

class AnkiNote:

    noteId: int
    profile: str
    tags: list[str]
    fields: dict[str, AnkiField]
    modelName: str
    mod: int
    cards: list[int]

    class AnkiField(TypedDict):
        value: str
        order: int

    def __init__(
        self,
        noteId: int,
        profile: str,
        tags: list[str],
        fields: dict[str, AnkiField],
        modelName: str,
        mod: int,
        cards: list[int]
    ):
        self.noteId = noteId
        self.profile = profile
        self.tags = tags
        self.fields = fields
        self.modelName = modelName
        self.mod = mod
        self.cards = cards

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> 'AnkiNote':
        """Construct a Note instance from a dictionary with the correct format."""
        return cls(
            noteId=data['noteId'],
            profile=data['profile'],
            tags=data['tags'],
            fields=data['fields'],
            modelName=data['modelName'],
            mod=data['mod'],
            cards=data['cards']
        )


    def unique_fields(self) -> list[str]:
        sorted_fields = sorted(self.fields.items(), key=lambda item: item[1]['order'])
        return [key for key, _ in sorted_fields]

    def ordered_fields(self) -> dict[str, str]:
        sorted_fields = sorted(self.fields.items(), key=lambda item: item[1]['order'])
        as_dict = {key: value['value'] for key, value in sorted_fields}
        return as_dict

    def to_data_source_item(self) -> DataSourceItem:
        list =  [
            FieldValue(key, value["value"], value["order"])
            for key, value in self.fields.items()
        ]
        return DataSourceItem(str(self.noteId), list)

@dataclass
class AnkiUpdateNoteFieldRequest:
    id: int
    fields: dict[str, str]

    def __init__(self, note_id: str, field_key: str, field_value: str):

        self.id =  int(note_id)
        self.fields = {
            field_key: field_value
        }

    def to_dict(self):
        return asdict(self)


class AnkiDeck(DataSource):
    """
    Provides a connection to an AnkiDeck

    Note that we only cache a VERY MINIMAL amount of data. It is entirely
    possible for the user to make changes to notes, decks and so on while this
    is running, and we have no way to know. Therefore it's safer to make new
    calls when needed.
    """
    deck_name: str
    _connect: InvokeAnkiConnect
    _note_fields: list[str]

    # Used for quick reference to obtain e.g. available fields.
    _cached_id: str | None = None

    def __init__(self, deck_name: str, anki_connect: InvokeAnkiConnect):
        self.deck_name = deck_name
        self._connect = anki_connect

    @override
    def get_title(self) -> str:
        return self.deck_name

    @override
    async def get_fields(self) -> list[str]:

        # Return cached, otherwise retrieve
        if self._cached_id is not None:
            note = await self._get_note_info(self._cached_id)
            if note is None:
                # It's possible the cached note id has been deleted by the user,
                # so check for valid data again.
                all_notes = await self._get_all_note_ids()
                if len(all_notes) > 0:
                    return await self.get_fields()

                raise Exception("Unable to retrieve available fields as Note was None!")

            self._note_fields = note.unique_fields()
            return self._note_fields

        else:
            note_ids = await self._get_all_note_ids()
            note = await self._get_note_info(note_ids[0])

            if note is None:
                raise Exception("Unable to retrieve available fields as Note was None!")

            self._note_fields = note.unique_fields()
            return self._note_fields

    @override
    async def get_all_items(self) -> list[DataSourceItem]:
        all_notes = await self._get_all_notes_in_deck()
        as_dsi = [note.to_data_source_item() for note in all_notes]
        return as_dsi

    @override
    async def get_item_by_id(self, item_id: str) -> DataSourceItem:
        note = await self._get_note_info(item_id)
        assert note
        return note.to_data_source_item()

    @override
    async def get_item_at_index(self, index: int) -> DataSourceItem:
        note_ids = await self._get_all_note_ids();
        note = await self._get_note_info(note_ids[index])
        assert note
        return note.to_data_source_item()

    @override
    async def get_item_batch(self,
                             start: int | None,
                             end: int | None,
                             sort_field: str,
                             sort_direction: OrderDirection) -> list[DataSourceItem]:
        # TODO: Support sort_direction!
        items = await self.get_all_items()
        sorted_items = sorted(
            (item for item in items),
            key=lambda item: str(item.props[sort_field].value.lower() or "???")
        )
        batch = sorted_items[start:end]
        return batch


    @override
    async def update_field_value(self, item_id: str, field_id: str, value: str) -> bool:
        try:
            req = AnkiUpdateNoteFieldRequest(item_id, field_id, value)
            await self._connect("updateNoteFields", note=req.to_dict())
            return True
        except Exception:
            return False

    async def _get_all_note_ids(self) -> list[str]:
        """
        The AnkiConnect API does not allow you to query a single card in a deck
        (unless you have more information on it, e.g. an id). Therefore we query
        every single note in the deck.
        """
        note_ids: list[str] = await self._connect("findNotes", query=f'deck:"{self.deck_name}"')

        if not note_ids:
            return []

        self._cached_id = note_ids[0]
        return note_ids

    async def _get_all_notes_in_deck(self) -> list[AnkiNote]:
        res = await self._connect("notesInfo", query=f'deck:"{self.deck_name}"')

        if not res:
            return []

        notes = [AnkiNote.from_dict(raw) for raw in res]
        return notes

    async def _get_note_info(self, id: str) -> AnkiNote | None:
        try:
            notes_info = await self._connect("notesInfo", notes=[int(id)])
            if isinstance(notes_info, list) and len(notes_info) > 0: # type: ignore
                note = AnkiNote.from_dict(cast(dict[str, Any], notes_info[0]))
                return note

            print("Unable to retrieve note with provided id...")
            return None

        except Exception as ex:
            print("Error in _get_note_info", ex)
            return None


class AnkiProviderSettings(BaseModel):
    api_url: str = Field("http://localhost:8765")


class AnkiProvider(DatasourceProviderPlugin[AnkiProviderSettings]):

    api_url: str
    _decks_cache: list[str] | None

    def __init__(self):
        self._state: PluginState = "uninitialized"

    @override
    async def initialize(self, settings: AnkiProviderSettings) -> PluginInitializationResult:
        self.api_url = settings.api_url
        self._decks_cache = None

        # Attempt to connect using AnkiConnect - this ensures the connection is valid.
        try:
            res = await self._invoke("requestPermission")
            print(res)
        except Exception as ex:
            self._state = "error"
            return PluginInitializationResult(False, str(ex))

        self._state = "ready"
        return PluginInitializationResult(True, None)

    @override
    def default_settings(self) -> AnkiProviderSettings:
        return AnkiProviderSettings(api_url="http://localhost:8765")

    @property
    @override
    def name(self) -> str:
        return "anki"

    @property
    @override
    def plugin_type(self) -> PluginType:
        return "datasource_provider"

    @property
    @override
    def version(self) -> str:
        return "0.0.0.1-alpha"

    @override
    def get_settings_schema(self) -> type[BaseModel]:
        return AnkiProviderSettings

    @override
    def render_settings_ui(self) -> Widget:
        # TODO: Render Textual-based settings UI
        ...

    @override
    async def get_all_data_sources(self) -> list[str]:
        if self._decks_cache is not None:
            return self._decks_cache

        self._decks_cache = await self._invoke("deckNames")
        return cast(list[str], self._decks_cache)

    @override
    async def get_data_source(self, source_id: str) -> DataSource | None:
        return AnkiDeck(source_id, self._invoke)

    async def _invoke(self, action: str, **params: Any):
        payload: dict[str, Any] = {
            "action": action,
            "version": 6,
            "params": params
        }
        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(self.api_url, json=payload)
                response.raise_for_status()
                result = response.json()
                if result.get("error"):
                    raise Exception(result["error"])
                return result.get("result")
        except httpx.ConnectError:
            # TODO Gracefully handle when this (or other plugin issues) happen
            raise Exception("Could not connect to AnkiConnect. Is Anki running and the AnkiConnect extension installed?")
