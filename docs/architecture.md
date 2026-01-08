TODO: WIP. This mainly explains the file structure so far, with very little information on actual architectural details. Would be nice to add in future.

# File Structure


## /core
Core business logic which can be referenced by code within the /modules folder. Should be pure logic - No UI 

## core/plugin_interface
Defines several interfaces that must be met for anything with the /plugins
directory

## /common
Composable common classes, protocols and functions. These can be used freely by any classes within the /modules folder, /plugins and so on. 

E.g. generic file management, database access, common protocols (serializable etc)

## /modules
Think of this as micro-services within a web application. Each module should
be responsible for implementing its own UI as well as classes and models which
are required for it to operate. Can references models within /core, as that will be the majority of the functionality it is implementing

## /plugins
Contains plugins which implement one of several interfaces found within core/plugin_interface. This folder is special in that users can add their own interfaces to this folder (or obtain them from others using a special tool built into the app). Any identified plugin will be loaded at runtime and available for the user within the app.

## /db_scripts
Contains .sql files relating to schema migrations mainly, as well as (potentially) other scripts.

## /ui
Contains generic UI components for use by module-specific ui (within /modules)

## /styles
Contains global .tcss files for use with Textual. Plugins should refrain, where
possible, from defining their own styles (layouts are fine), and instead stick with Widgets and styles provided by this project.