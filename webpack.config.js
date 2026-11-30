const path = require('path');
const webpack = require('webpack');
const TerserPlugin = require('terser-webpack-plugin');
const packagejson = require('./package.json');

const dashLibraryName = packagejson.name.replace(/-/g, '_');

module.exports = (env, argv) => {

    let mode;

    const overrides = module.exports || {};

    // if user specified mode flag take that value
    if (argv && argv.mode) {
        mode = argv.mode;
    }

    // else if configuration object is already set (module.exports) use that value
    else if (overrides.mode) {
        mode = overrides.mode;
    }

    // else take webpack default (production)
    else {
        mode = 'production';
    }

    let filename = (overrides.output || {}).filename;
    if (!filename) {
        const modeSuffix = mode === 'development' ? 'dev' : 'min';
        filename = `${dashLibraryName}.${modeSuffix}.js`;
    }

    const entry = overrides.entry || {
        main: {
            import: './src/lib/index.js',
            library: {name: dashLibraryName, type: 'window'},
        },
    };

    const devtool = overrides.devtool || 'source-map';

    const externals = ('externals' in overrides) ? overrides.externals : ({
        react: 'React',
        'react-dom': 'ReactDOM',
        'plotly.js': 'Plotly',
        'prop-types': 'PropTypes',
    });

    return {
        mode,
        entry,
        output: {
            path: (overrides.output || {}).path || path.resolve(__dirname, dashLibraryName),
            chunkFilename: 'monaco-[name].[contenthash:12].js',
            assetModuleFilename: 'monaco-[name].[contenthash:12][ext]',
            filename,
            publicPath: 'auto',
            clean: overrides.entry ? false : {keep: /\.(py|json)$/},
        },
        devtool,
        devServer: {
            static: {
                directory: path.join(__dirname, '/')
            }
        },
        externals,
        module: {
            rules: [
                {
                    test: /\.jsx?$/,
                    exclude: /node_modules/,
                    use: {
                        loader: 'babel-loader',
                    },
                },
                {
                    test: /\.css$/,
                    use: [
                        {
                            loader: 'style-loader',
                        },
                        {
                            loader: 'css-loader',
                        },
                    ],
                },
                {
                    test: /\.(ttf|woff2?)$/,
                    type: 'asset/resource',
                },
                {
                    // MonacoEnvironment supplies every worker; do not emit
                    // duplicate bundles for Monaco's unused auto-worker path.
                    test: /[\\/]monaco-editor[\\/].*[\\/](workerManager|editorWorkerService)\.js$/,
                    parser: {worker: false, url: false},
                },
            ],
        },
        optimization: {
            minimizer: [new TerserPlugin({parallel: false})],
            splitChunks: false,
        },
        plugins: [
            {
                apply(compiler) {
                    compiler.hooks.thisCompilation.tap('RuntimeAssets', (compilation) => {
                        compilation.hooks.processAssets.tap(
                            {
                                name: 'RuntimeAssets',
                                stage: webpack.Compilation.PROCESS_ASSETS_STAGE_REPORT,
                            },
                            () => {
                                const files = Object.keys(compilation.assets).filter(
                                    (file) => !file.endsWith('.LICENSE.txt')
                                ).sort();
                                compilation.emitAsset(
                                    'runtime-assets.json',
                                    new webpack.sources.RawSource(JSON.stringify(files, null, 2))
                                );
                            }
                        );
                    });
                },
            },
        ]
    }
};
