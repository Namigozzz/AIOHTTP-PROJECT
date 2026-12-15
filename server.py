from aiohttp import web
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from db import Session, Advertisement, init_db, close_db
from errors import HttpError
from schema import CreateAdvertisement, UpdateAdvertisement, validate


@web.middleware
async def error_middleware(request, handler):
    try:
        return await handler(request)
    except HttpError as err:
        return web.json_response(
            {"error": err.message},
            status=err.status_code
        )


@web.middleware
async def db_session_middleware(request, handler):
    async with Session() as session:
        request["session"] = session
        return await handler(request)


async def get_advertisement(session, advertisement_id: int) -> Advertisement:
    advertisement = await session.get(Advertisement, advertisement_id)

    if advertisement is None:
        raise HttpError(404, "Advertisement not found")

    return advertisement


async def add_advertisement(session, advertisement: Advertisement):
    session.add(advertisement)

    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HttpError(400, "Advertisement already exists")


async def get_advertisements(request):
    session = request["session"]
    advertisement_id = request.match_info.get("advertisement_id")

    if advertisement_id is not None:
        advertisement = await get_advertisement(
            session, int(advertisement_id)
        )
        return web.json_response(advertisement.dict)

    result = await session.execute(select(Advertisement))
    advertisements = result.scalars().all()

    return web.json_response(
        [advertisement.dict for advertisement in advertisements]
    )


async def create_advertisement(request):
    session = request["session"]

    json_data = validate(
        await request.json(),
        CreateAdvertisement
    )

    advertisement = Advertisement(**json_data)

    await add_advertisement(session, advertisement)

    return web.json_response(advertisement.id_dict)


async def update_advertisement(request):
    session = request["session"]
    advertisement_id = int(request.match_info["advertisement_id"])

    json_data = validate(
        await request.json(),
        UpdateAdvertisement
    )

    advertisement = await get_advertisement(
        session, advertisement_id
    )

    if "title" in json_data:
        advertisement.title = json_data["title"]

    if "description" in json_data:
        advertisement.description = json_data["description"]

    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HttpError(400, "Advertisement already exists")

    return web.json_response(advertisement.dict)


async def delete_advertisement(request):
    session = request["session"]
    advertisement_id = int(request.match_info["advertisement_id"])

    advertisement = await get_advertisement(
        session, advertisement_id
    )

    await session.delete(advertisement)
    await session.commit()

    return web.Response(status=204)


app = web.Application(
    middlewares=[
        error_middleware,
        db_session_middleware
    ]
)


app.on_startup.append(init_db)
app.on_cleanup.append(close_db)

app.router.add_get(
    "/api/v1/advertisements",
    get_advertisements
)
app.router.add_post(
    "/api/v1/advertisements",
    create_advertisement
)
app.router.add_get(
    "/api/v1/advertisements/{advertisement_id:\\d+}",
    get_advertisements
)
app.router.add_patch(
    "/api/v1/advertisements/{advertisement_id:\\d+}",
    update_advertisement
)
app.router.add_delete(
    "/api/v1/advertisements/{advertisement_id:\\d+}",
    delete_advertisement
)

web.run_app(app)
