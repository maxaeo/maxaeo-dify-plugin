from dify_plugin import DifyPluginEnv, Plugin

# Ask AI Platform and Check Brand Visibility wait up to 300 seconds for answers. Leave headroom.
plugin = Plugin(DifyPluginEnv(MAX_REQUEST_TIMEOUT=360))

if __name__ == "__main__":
    plugin.run()
