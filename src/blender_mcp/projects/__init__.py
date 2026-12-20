"""Project depot: folder-per-project storage, Blender builds and the GUI session launcher.

Layout of one project (``<depot>/<slug>/``)::

    project.json    metadata (title, description, category, tags, last build)
    build.py        optional bpy script that builds the scene from nothing
    scene.blend     the scene; built from build.py, or saved from a live session
    thumbnail.png   640 px wide render
    exports/        optional files a build writes (glTF, OBJ, ...)
"""
