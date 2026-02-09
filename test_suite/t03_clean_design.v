module shift_register(
    input clk,
    input rst_n,
    input data_in,
    output reg [7:0] data_out
);
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n)
            data_out <= 8'b0;
        else
            data_out <= {data_out[6:0], data_in};
    end
endmodule
