/* Private RAM test only. One owner-selected public key per invocation. */
static const uint32_t tez_os_version[3] = {0,1,39};
static const uint64_t tez_os_build = 100;
static TezGrant tez_grants[1] = {
    {.floor = {1,0,0}, .uid = 1000, .url = ""}
};
